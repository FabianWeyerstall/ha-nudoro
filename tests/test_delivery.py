"""End-to-end tests of delivery, buttons, actions and the new entities."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigSubentryData
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.nudoro.const import (
    CONF_ADMIN,
    CONF_CATEGORIES,
    CONF_DETECTORS,
    CONF_NOTIFY_SERVICE,
    CONF_SHADOW_MODE,
    DOMAIN,
    EVENT_NOTIFICATION_ACTION,
    SUBENTRY_RECIPIENT,
)
from custom_components.nudoro.core.detectors import DETECTOR_IDS

DOOR = "binary_sensor.front_door"
PHONE = "mobile_app_pixel"
# Midday in the test time zone (US/Pacific), outside the quiet hours.
MIDDAY = "2026-12-01 20:00:00+00:00"


@pytest.fixture
def phone(hass: HomeAssistant) -> list[ServiceCall]:
    """Capture what is sent to the phone."""
    return async_mock_service(hass, "notify", PHONE)


async def setup_nudoro(
    hass: HomeAssistant, *, shadow: bool = False, **options: Any
) -> MockConfigEntry:
    """Set up Nudoro with one admin recipient."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        minor_version=2,
        options={
            CONF_SHADOW_MODE: shadow,
            CONF_DETECTORS: [d for d in DETECTOR_IDS if d != "baseline"],
            **options,
        },
        subentries_data=[
            ConfigSubentryData(
                data={
                    CONF_NOTIFY_SERVICE: PHONE,
                    CONF_ADMIN: True,
                    CONF_CATEGORIES: [],
                },
                subentry_type=SUBENTRY_RECIPIENT,
                title="Fabian",
                unique_id=None,
            )
        ],
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def leave_door_open(hass: HomeAssistant) -> None:
    """Everyone is away and the front door is open."""
    hass.states.async_set("person.fabian", "not_home")
    hass.states.async_set(
        DOOR, "on", {"device_class": "door", "friendly_name": "Front door"}
    )


def entity_id(
    hass: HomeAssistant, platform: str, key: str, entry: MockConfigEntry
) -> str:
    """Return the entity ID of one of Nudoro's entities."""
    found = er.async_get(hass).async_get_entity_id(
        platform, DOMAIN, f"{entry.entry_id}_{key}"
    )
    assert found is not None
    return found


async def test_push_with_buttons(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, phone: list[ServiceCall]
) -> None:
    """An immediate finding goes out once, with buttons and a tag."""
    freezer.move_to(MIDDAY)
    leave_door_open(hass)
    entry = await setup_nudoro(hass)

    assert len(phone) == 1
    data = phone[0].data
    assert data["message"] == "Nobody is home and Front door is open"
    assert data["data"]["tag"].startswith("nudoro-")
    assert [a["title"] for a in data["data"]["actions"]] == [
        "Got it",
        "Later",
        "Annoying",
        "Helpful",
    ]
    finding = entry.runtime_data.store.open_findings()[0]
    assert finding.status == "delivered"
    assert finding.delivered_to == (entry.runtime_data.recipients[0].id,)

    # Another evaluation does not send it again.
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=1))
    await hass.async_block_till_done()
    assert len(phone) == 1


async def test_shadow_mode_sends_nothing(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, phone: list[ServiceCall]
) -> None:
    """In shadow mode nobody is notified."""
    freezer.move_to(MIDDAY)
    leave_door_open(hass)
    entry = await setup_nudoro(hass, shadow=True)
    assert phone == []
    assert await entry.runtime_data.async_send_digest() == 0


async def test_buttons_answer(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, phone: list[ServiceCall]
) -> None:
    """Got it hides the finding and removes the push; Helpful rates it."""
    freezer.move_to(MIDDAY)
    leave_door_open(hass)
    entry = await setup_nudoro(hass)
    finding = entry.runtime_data.store.open_findings()[0]
    actions = {a["title"]: a["action"] for a in phone[0].data["data"]["actions"]}

    hass.bus.async_fire(EVENT_NOTIFICATION_ACTION, {"action": actions["Helpful"]})
    await hass.async_block_till_done()
    assert finding.feedback == "helpful"

    hass.bus.async_fire(EVENT_NOTIFICATION_ACTION, {"action": actions["Got it"]})
    await hass.async_block_till_done()
    assert finding.acknowledged_at is not None
    assert phone[-1].data == {
        "message": "clear_notification",
        "data": {"tag": phone[0].data["data"]["tag"]},
    }

    # Buttons of other apps and unknown findings are ignored.
    hass.bus.async_fire(EVENT_NOTIFICATION_ACTION, {"action": "OTHER_APP"})
    hass.bus.async_fire(
        EVENT_NOTIFICATION_ACTION, {"action": "NUDORO_ACK_000000000000"}
    )
    await hass.async_block_till_done()


async def test_later_reminds_again(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, phone: list[ServiceCall]
) -> None:
    """Later hides the finding for an hour, then it is pushed again."""
    freezer.move_to(MIDDAY)
    leave_door_open(hass)
    await setup_nudoro(hass)
    tag = phone[0].data["data"]["tag"]
    actions = {a["title"]: a["action"] for a in phone[0].data["data"]["actions"]}
    hass.bus.async_fire(EVENT_NOTIFICATION_ACTION, {"action": actions["Later"]})
    await hass.async_block_till_done()

    def pushes_of_this_finding() -> int:
        return sum(
            1
            for call in phone
            if call.data["message"] != "clear_notification"
            and call.data["data"]["tag"] == tag
        )

    assert pushes_of_this_finding() == 1
    freezer.tick(timedelta(minutes=30))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert pushes_of_this_finding() == 1

    freezer.tick(timedelta(minutes=31))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert pushes_of_this_finding() == 2


async def test_closing_sends_an_all_clear(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, phone: list[ServiceCall]
) -> None:
    """When the door closes, the warning on the phone turns into an all-clear."""
    freezer.move_to(MIDDAY)
    leave_door_open(hass)
    await setup_nudoro(hass)
    tag = phone[0].data["data"]["tag"]

    hass.states.async_set(DOOR, "off", {"device_class": "door"})
    freezer.tick(timedelta(seconds=5))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    last = phone[-1].data
    assert last["title"] == "All clear"
    assert last["message"] == "Front door: back to normal."
    assert last["data"]["tag"] == tag  # replaces the warning
    assert last["data"]["push"] == {"interruption-level": "passive"}
    assert "actions" not in last["data"]


async def test_closing_removes_the_push_without_all_clear(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, phone: list[ServiceCall]
) -> None:
    """With the all-clear switched off, the notification just disappears."""
    freezer.move_to(MIDDAY)
    leave_door_open(hass)
    await setup_nudoro(hass, all_clear=False)
    tag = phone[0].data["data"]["tag"]

    hass.states.async_set(DOOR, "off", {"device_class": "door"})
    freezer.tick(timedelta(seconds=5))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert phone[-1].data == {"message": "clear_notification", "data": {"tag": tag}}


async def test_quiet_hours_hold_back(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, phone: list[ServiceCall]
) -> None:
    """At night nothing goes out; in the morning the open finding does."""
    freezer.move_to("2026-12-02 07:00:00+00:00")  # 23:00 in US/Pacific
    leave_door_open(hass)
    await setup_nudoro(hass)
    assert phone == []

    freezer.move_to("2026-12-02 15:01:00+00:00")  # 07:01
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert "Nobody is home and Front door is open" in {c.data["message"] for c in phone}


async def test_daily_brief(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, phone: list[ServiceCall]
) -> None:
    """Digest findings arrive in one brief at the set time, only once."""
    freezer.move_to(MIDDAY)
    hass.states.async_set(
        "sensor.remote_battery",
        "5",
        {
            "device_class": "battery",
            "unit_of_measurement": "%",
            "friendly_name": "Remote",
        },
    )
    entry = await setup_nudoro(hass, digest_time="19:00:00")
    assert phone == []

    freezer.move_to("2026-12-02 03:00:00+00:00")  # 19:00 in US/Pacific
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert len(phone) == 1
    assert phone[0].data["title"] == "Nudoro: daily brief"
    assert phone[0].data["message"] == "• Remote: battery at 5 %"

    # Nothing new: no second brief.
    assert await entry.runtime_data.async_send_digest() == 0


async def test_entities_and_actions(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, phone: list[ServiceCall]
) -> None:
    """Switch, button, event entity and actions work together."""
    freezer.move_to(MIDDAY)
    entry = await setup_nudoro(hass, shadow=True)
    event_entity = entity_id(hass, "event", "new_finding", entry)
    assert hass.states.get(event_entity).state == "unknown"

    leave_door_open(hass)
    freezer.tick(timedelta(seconds=5))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    event_state = hass.states.get(event_entity)
    assert event_state.attributes["event_type"] == "security"
    assert event_state.attributes["detector"] == "nobody_home_open"

    response = await hass.services.async_call(
        DOMAIN, "get_findings", {}, blocking=True, return_response=True
    )
    [finding] = response["findings"]
    await hass.services.async_call(
        DOMAIN,
        "feedback",
        {"finding_id": finding["uid"], "feedback": "annoying"},
        blocking=True,
    )
    await hass.services.async_call(
        DOMAIN, "acknowledge", {"finding_id": finding["uid"]}, blocking=True
    )
    response = await hass.services.async_call(
        DOMAIN, "get_findings", {}, blocking=True, return_response=True
    )
    assert response["findings"] == []
    response = await hass.services.async_call(
        DOMAIN,
        "get_findings",
        {"include_hidden": True},
        blocking=True,
        return_response=True,
    )
    assert response["findings"][0]["feedback"] == "annoying"

    # Shadow mode off through the switch: the entry reloads and delivers.
    switch = entity_id(hass, "switch", "shadow_mode", entry)
    assert hass.states.get(switch).state == "on"
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": switch}, blocking=True
    )
    await hass.async_block_till_done()
    assert entry.options[CONF_SHADOW_MODE] is False
    assert entry.runtime_data.shadow_mode is False
    assert hass.states.get(switch).state == "off"

    button = entity_id(hass, "button", "send_digest", entry)
    await hass.services.async_call(
        "button", "press", {"entity_id": button}, blocking=True
    )
    response = await hass.services.async_call(
        DOMAIN, "send_digest", {}, blocking=True, return_response=True
    )
    assert response == {"sent": 0}


async def test_actions_errors(hass: HomeAssistant) -> None:
    """Unknown findings and a missing setup give clear errors."""
    from homeassistant.exceptions import ServiceValidationError

    entry = await setup_nudoro(hass, shadow=True)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "acknowledge", {"finding_id": "nope"}, blocking=True
        )
    await hass.config_entries.async_unload(entry.entry_id)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "get_findings", {}, blocking=True, return_response=True
        )


async def test_missing_phone_is_harmless(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """A recipient whose notify service is gone gets nothing, nothing breaks."""
    freezer.move_to(MIDDAY)
    leave_door_open(hass)
    entry = await setup_nudoro(hass)
    finding = entry.runtime_data.store.open_findings()[0]
    assert finding.delivered_to == ()


async def test_which_changes_trigger_an_evaluation(hass: HomeAssistant) -> None:
    """Contacts trigger at once; numeric sensors and attribute updates do not."""
    from homeassistant.core import State

    entry = await setup_nudoro(hass, shadow=True)
    watched = entry.runtime_data._is_watched

    def change(entity_id: str, old: str | None, new: str) -> dict[str, Any]:
        return {
            "entity_id": entity_id,
            "old_state": None if old is None else State(entity_id, old),
            "new_state": State(entity_id, new),
        }

    assert watched(change(DOOR, "off", "on"))
    assert watched(change(DOOR, None, "on"))
    assert watched(change("switch.pool_pump", "off", "on"))
    assert not watched(change(DOOR, "on", "on"))
    assert not watched(change("sensor.house_power", "512", "530"))
    assert not watched(change("light.kitchen", "off", "on"))
