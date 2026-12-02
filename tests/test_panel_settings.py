"""Tests for the settings the panel can change: recipients, device lists and
relearning normal values after a device got a new job."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigSubentryData
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_mock_service,
)
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from custom_components.nudoro.adapters.targets import (
    normalize_target,
    notify_targets,
)
from custom_components.nudoro.const import (
    CONF_ADMIN,
    CONF_CATEGORIES,
    CONF_DETECTORS,
    CONF_NOTIFY_SERVICE,
    CONF_PERSON,
    CONF_SHADOW_MODE,
    DOMAIN,
    SUBENTRY_RECIPIENT,
)
from custom_components.nudoro.core.detectors import DETECTOR_IDS
from custom_components.nudoro.core.models import Category, Finding

PHONE = "mobile_app_pixel"
TELEGRAM = "notify.telegram_familie"
DOOR = "binary_sensor.front_door"
MIDDAY = "2026-12-01 20:00:00+00:00"


async def ws_call(client: Any, **message: Any) -> dict[str, Any]:
    """Send one command and return the response."""
    await client.send_json_auto_id(message)
    return await client.receive_json()


def add_targets(hass: HomeAssistant) -> None:
    """A phone with the Companion App and a Telegram notify entity."""
    async_mock_service(hass, "notify", PHONE)
    hass.states.async_set(TELEGRAM, "unknown", {"friendly_name": "Telegram Familie"})


async def setup_nudoro(
    hass: HomeAssistant, *, shadow: bool = True, recipients: list[Any] | None = None
) -> MockConfigEntry:
    """Set up Nudoro without the baseline (no recorder in these tests)."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        minor_version=5,
        options={
            CONF_SHADOW_MODE: shadow,
            CONF_DETECTORS: [d for d in DETECTOR_IDS if d != "baseline"],
        },
        subentries_data=recipients or [],
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_targets_include_notify_entities(hass: HomeAssistant) -> None:
    """Phones come first, then notify entities; both can be stored."""
    add_targets(hass)
    targets = notify_targets(hass)
    assert targets[0] == {"value": PHONE, "name": "Pixel", "kind": "app"}
    assert {"value": TELEGRAM, "name": "Telegram Familie", "kind": "entity"} in targets
    assert all(t["value"] != "send_message" for t in targets)

    assert normalize_target(hass, PHONE) == PHONE
    assert normalize_target(hass, f"notify.{PHONE}") == PHONE
    assert normalize_target(hass, TELEGRAM) == TELEGRAM
    assert normalize_target(hass, "notify.nope") is None
    assert normalize_target(hass, "") is None


async def test_recipients_from_the_panel(
    hass: HomeAssistant, hass_ws_client: WebSocketGenerator
) -> None:
    """Recipients can be added, changed and removed in the panel."""
    add_targets(hass)
    hass.states.async_set("person.ina", "home", {"friendly_name": "Ina"})
    entry = await setup_nudoro(hass)
    client = await hass_ws_client(hass)

    info = (await ws_call(client, type="nudoro/recipients"))["result"]
    assert info["recipients"] == []
    assert [t["value"] for t in info["targets"]] == [PHONE, TELEGRAM]
    assert info["persons"] == [{"entity_id": "person.ina", "name": "Ina"}]
    assert "security" in info["categories"]

    added = await ws_call(
        client,
        type="nudoro/save_recipient",
        name="Familie",
        target=TELEGRAM,
        categories=["security", "nonsense"],
        person="person.ina",
    )
    assert added["success"]
    recipient_id = added["result"]["recipient_id"]
    subentry = entry.subentries[recipient_id]
    assert subentry.title == "Familie"
    assert subentry.subentry_type == SUBENTRY_RECIPIENT
    assert dict(subentry.data) == {
        CONF_NOTIFY_SERVICE: TELEGRAM,
        CONF_ADMIN: False,
        CONF_CATEGORIES: ["security"],
        CONF_PERSON: "person.ina",
    }
    [recipient] = entry.runtime_data.recipients
    assert recipient.categories == frozenset({Category.SECURITY})

    changed = await ws_call(
        client,
        type="nudoro/save_recipient",
        recipient_id=recipient_id,
        name="Fabian",
        target=f"notify.{PHONE}",
        admin=True,
    )
    assert changed["result"] == {"recipient_id": recipient_id}
    subentry = entry.subentries[recipient_id]
    assert subentry.title == "Fabian"
    assert subentry.data[CONF_NOTIFY_SERVICE] == PHONE
    assert subentry.data[CONF_ADMIN] is True
    assert CONF_PERSON not in subentry.data

    unknown = await ws_call(
        client, type="nudoro/save_recipient", name="X", target="notify.gone"
    )
    assert unknown["error"]["code"] == "unknown_target"

    removed = await ws_call(
        client, type="nudoro/remove_recipient", recipient_id=recipient_id
    )
    assert removed["success"]
    assert recipient_id not in entry.subentries
    again = await ws_call(
        client, type="nudoro/remove_recipient", recipient_id=recipient_id
    )
    assert again["error"]["code"] == "not_found"


async def test_push_to_a_notify_entity(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """A notify entity gets the text through notify.send_message."""
    freezer.move_to(MIDDAY)
    add_targets(hass)
    sent = async_mock_service(hass, "notify", "send_message")
    hass.states.async_set("person.fabian", "not_home")
    hass.states.async_set(
        DOOR, "on", {"device_class": "door", "friendly_name": "Front door"}
    )
    entry = await setup_nudoro(
        hass,
        shadow=False,
        recipients=[
            ConfigSubentryData(
                data={CONF_NOTIFY_SERVICE: TELEGRAM, CONF_ADMIN: True},
                subentry_type=SUBENTRY_RECIPIENT,
                title="Familie",
                unique_id=None,
            )
        ],
    )
    assert len(sent) == 1
    assert sent[0].data["entity_id"] == TELEGRAM
    assert sent[0].data["message"] == "Nobody is home and Front door is open"

    # Acknowledging does not try to clear a push on a notify entity.
    finding = entry.runtime_data.store.open_findings()[0]
    await entry.runtime_data.async_answer(finding, "ACK")
    await hass.async_block_till_done()
    assert len(sent) == 1


async def test_new_normal(
    hass: HomeAssistant, hass_ws_client: WebSocketGenerator
) -> None:
    """A device with a new job learns its normal values again from now on."""
    entry = await setup_nudoro(hass)
    runtime = entry.runtime_data
    finding = runtime.store.add(
        Finding(
            key="baseline_day:sensor.shelly_wohnzimmer_energy",
            detector="baseline",
            category=Category.ENERGY,
            reason="far above normal",
            entity_ids=("sensor.shelly_wohnzimmer_energy",),
        )
    )
    client = await hass_ws_client(hass)
    response = await ws_call(client, type="nudoro/new_normal", finding_id=finding.uid)
    assert response["result"] == {"relearning": ["sensor.shelly_wohnzimmer_energy"]}
    await hass.async_block_till_done()
    assert finding.acknowledged_at is not None
    since = runtime.baseline.relearn_since["sensor.shelly_wohnzimmer_energy"]
    assert runtime._data_to_store()["relearn"] == {
        "sensor.shelly_wohnzimmer_energy": since.isoformat()
    }

    # It survives a restart.
    runtime.baseline.relearn_since.clear()
    runtime._restore_relearn({"sensor.a": since.isoformat(), "sensor.b": "nonsense"})
    assert runtime.baseline.relearn_since == {"sensor.a": since}

    missing = await ws_call(client, type="nudoro/new_normal", finding_id="nope")
    assert missing["error"]["code"] == "not_found"


async def test_real_notifications_switch(
    hass: HomeAssistant, hass_ws_client: WebSocketGenerator
) -> None:
    """The panel switches shadow mode off (real notifications) and on."""
    entry = await setup_nudoro(hass)
    client = await hass_ws_client(hass)
    response = await ws_call(client, type="nudoro/set_shadow", enabled=False)
    assert response["result"] == {"shadow_mode": False}
    await hass.async_block_till_done()
    assert entry.options[CONF_SHADOW_MODE] is False
    assert entry.runtime_data.shadow_mode is False

    await ws_call(client, type="nudoro/set_shadow", enabled=True)
    await hass.async_block_till_done()
    assert entry.runtime_data.shadow_mode is True


def add_sensor(
    hass: HomeAssistant,
    entity_id: str,
    state: str,
    area: str | None = None,
    **attrs: Any,
) -> None:
    """Register an entity (optionally in an area) and set its state."""
    from homeassistant.helpers import area_registry as ar, entity_registry as er

    domain, object_id = entity_id.split(".")
    registry = er.async_get(hass)
    entry = registry.async_get_or_create(
        domain, "test", object_id, suggested_object_id=object_id
    )
    assert entry.entity_id == entity_id
    if area:
        area_id = (
            ar.async_get(hass).async_get_area_by_name(area)
            or ar.async_get(hass).async_create(area)
        ).id
        registry.async_update_entity(entity_id, area_id=area_id)
    hass.states.async_set(entity_id, state, attrs)


async def test_groups_show_rooms_and_take_changes(
    hass: HomeAssistant, hass_ws_client: WebSocketGenerator
) -> None:
    """A group lists its devices with rooms; devices can go, come back or be added."""
    add_sensor(hass, "binary_sensor.wasser_bad", "off", "Bad", device_class="moisture")
    add_sensor(
        hass, "binary_sensor.regensensor", "off", device_class="moisture"
    )  # weather station: not a leak
    add_sensor(hass, "binary_sensor.leckage_keller", "off", "Keller")
    add_sensor(hass, "binary_sensor.kellertuer_kontakt", "off", "Keller")
    entry = await setup_nudoro(hass)
    runtime = entry.runtime_data
    client = await hass_ws_client(hass)

    alarms = (await ws_call(client, type="nudoro/group", group="alarms"))["result"]
    assert [(m["entity_id"], m["area"], m["detail"]) for m in alarms["members"]] == [
        ("binary_sensor.wasser_bad", "Bad", "moisture")
    ]
    assert alarms["members"][0]["new"] is False  # there from the start
    candidates = [c["entity_id"] for c in alarms["candidates"]]
    assert "binary_sensor.leckage_keller" in candidates
    assert runtime.coverage()["alarms"] == 1

    # Take the leak sensor out: it no longer raises an alarm.
    removed = (
        await ws_call(
            client,
            type="nudoro/group_change",
            group="alarms",
            entity_id="binary_sensor.wasser_bad",
            action="remove",
        )
    )["result"]
    assert removed["members"] == []
    assert removed["removed"] == [
        {"entity_id": "binary_sensor.wasser_bad", "name": "wasser bad", "area": "Bad"}
    ]
    assert entry.options["exclude_alarms"] == ["binary_sensor.wasser_bad"]
    hass.states.async_set(
        "binary_sensor.wasser_bad", "on", {"device_class": "moisture"}
    )
    await runtime.async_evaluate()
    assert not [
        f for f in runtime.store.open_findings() if f.detector == "safety_alarm"
    ]

    # Put it back, and add a sensor Nudoro did not recognise.
    await ws_call(
        client,
        type="nudoro/group_change",
        group="alarms",
        entity_id="binary_sensor.wasser_bad",
        action="restore",
    )
    added = (
        await ws_call(
            client,
            type="nudoro/group_change",
            group="alarms",
            entity_id="binary_sensor.leckage_keller",
            action="add",
        )
    )["result"]
    assert {(m["entity_id"], m["added"]) for m in added["members"]} == {
        ("binary_sensor.wasser_bad", False),
        ("binary_sensor.leckage_keller", True),
    }
    assert "exclude_alarms" not in entry.options
    assert entry.options["include_alarms"] == ["binary_sensor.leckage_keller"]
    await runtime.async_evaluate()
    assert [f.entity_ids for f in runtime.store.open_findings()] == [
        ("binary_sensor.wasser_bad",)
    ]

    # Removing a device added by hand simply takes it off the list.
    await ws_call(
        client,
        type="nudoro/group_change",
        group="alarms",
        entity_id="binary_sensor.leckage_keller",
        action="remove",
    )
    assert "include_alarms" not in entry.options
    assert "exclude_alarms" not in entry.options

    # A contact added to the openings is recognised as a door by its name.
    openings = (
        await ws_call(
            client,
            type="nudoro/group_change",
            group="openings",
            entity_id="binary_sensor.kellertuer_kontakt",
            action="add",
        )
    )["result"]
    assert [(m["entity_id"], m["detail"]) for m in openings["members"]] == [
        ("binary_sensor.kellertuer_kontakt", "door")
    ]
    assert openings["wait_times"] == {
        "window": 120,
        "door": 15,
        "garage": 15,
        "heating_window": 10,
    }

    batteries = (await ws_call(client, type="nudoro/group", group="batteries"))[
        "result"
    ]
    assert batteries["candidates"] is None

    unknown = await ws_call(
        client,
        type="nudoro/group_change",
        group="alarms",
        entity_id="binary_sensor.gone",
        action="add",
    )
    assert unknown["error"]["code"] == "not_found"


async def test_new_devices_are_marked(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """Devices that show up later are sorted in by themselves and marked new."""
    freezer.move_to(MIDDAY)
    add_sensor(hass, "binary_sensor.rauch_flur", "off", "Flur", device_class="smoke")
    entry = await setup_nudoro(hass)
    runtime = entry.runtime_data
    assert runtime.coverage()["new"] == []

    add_sensor(
        hass, "binary_sensor.rauch_kind", "off", "Kinderzimmer", device_class="smoke"
    )
    details = runtime.group_details("alarms")
    assert {m["entity_id"]: m["new"] for m in details["members"]} == {
        "binary_sensor.rauch_flur": False,
        "binary_sensor.rauch_kind": True,
    }
    [new] = runtime.coverage()["new"]
    assert new["entity_id"] == "binary_sensor.rauch_kind"
    assert new["groups"] == ["alarms", "availability"]
    assert "first_seen" in runtime._data_to_store()

    freezer.tick(timedelta(days=8))
    assert runtime.coverage()["new"] == []


async def test_wait_times(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """A window may stay open as long as set in the panel."""
    freezer.move_to(MIDDAY)
    add_sensor(hass, "binary_sensor.fenster_bad", "on", "Bad", device_class="window")
    entry = await setup_nudoro(hass)
    runtime = entry.runtime_data

    freezer.tick(timedelta(minutes=20))
    await runtime.async_evaluate()
    assert not runtime.store.open_findings()

    runtime.set_wait_times({"window": 15})
    assert entry.options["wait_times"] == {"window": 15}
    await runtime.async_evaluate()
    [finding] = runtime.store.open_findings()
    assert finding.detector == "open_too_long"

    # Back to learning: nothing custom is stored.
    runtime.set_wait_times({"window": None})
    assert "wait_times" not in entry.options


async def test_wait_times_from_the_panel(
    hass: HomeAssistant, hass_ws_client: WebSocketGenerator
) -> None:
    """The panel sets wait times within sensible limits."""
    entry = await setup_nudoro(hass)
    client = await hass_ws_client(hass)
    result = await ws_call(client, type="nudoro/set_wait_times", door=5, garage=30)
    assert result["result"] == {
        "wait_times": {"window": 120, "door": 5, "garage": 30, "heating_window": 10},
        "fixed_waits": ["door", "garage"],
    }
    assert entry.options["wait_times"] == {"door": 5, "garage": 30}
    result = await ws_call(client, type="nudoro/set_wait_times", door=None)
    assert result["result"]["fixed_waits"] == ["garage"]
    bad = await ws_call(client, type="nudoro/set_wait_times", door=0)
    assert not bad["success"]


async def test_options_form_keeps_panel_settings(hass: HomeAssistant) -> None:
    """Saving the options form does not drop what the panel set."""
    entry = await setup_nudoro(hass)
    entry.runtime_data.set_options(
        {"exclude_alarms": ["binary_sensor.x"], "wait_times": {"door": 5}}, reload=False
    )
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_SHADOW_MODE: True,
            CONF_DETECTORS: ["open_too_long"],
            "delivery": {
                "digest_time": "19:00:00",
                "quiet_start": "22:00:00",
                "quiet_end": "07:00:00",
                "daily_budget": 5,
            },
            "devices": {},
        },
    )
    await hass.async_block_till_done()
    assert entry.options["exclude_alarms"] == ["binary_sensor.x"]
    assert entry.options["wait_times"] == {"door": 5}
    assert entry.options[CONF_DETECTORS] == ["open_too_long"]


async def test_test_digest_always_arrives(
    hass: HomeAssistant, hass_ws_client: WebSocketGenerator
) -> None:
    """The panel's button sends a message even with nothing new, also in shadow mode."""
    add_targets(hass)
    sent = async_mock_service(hass, "notify", "send_message")
    await setup_nudoro(
        hass,
        recipients=[
            ConfigSubentryData(
                data={CONF_NOTIFY_SERVICE: TELEGRAM, CONF_ADMIN: True},
                subentry_type=SUBENTRY_RECIPIENT,
                title="Familie",
                unique_id=None,
            ),
            ConfigSubentryData(
                data={CONF_NOTIFY_SERVICE: "notify.gone", CONF_ADMIN: True},
                subentry_type=SUBENTRY_RECIPIENT,
                title="Alt",
                unique_id=None,
            ),
        ],
    )
    client = await hass_ws_client(hass)
    result = (await ws_call(client, type="nudoro/send_digest"))["result"]
    assert result == {
        "sent": 1,
        "results": [{"name": "Familie", "ok": True}, {"name": "Alt", "ok": False}],
    }
    [message] = sent
    assert "Nothing new, all is well." in message.data["message"]
    assert "Shadow mode is on" in message.data["message"]


async def test_all_clear_switch(
    hass: HomeAssistant, hass_ws_client: WebSocketGenerator
) -> None:
    """The all-clear message is on by default and can be switched off."""
    entry = await setup_nudoro(hass)
    assert entry.runtime_data.delivery_status()["all_clear"] is True
    client = await hass_ws_client(hass)
    result = await ws_call(client, type="nudoro/set_all_clear", enabled=False)
    assert result["result"] == {"all_clear": False}
    assert entry.options["all_clear"] is False
    assert entry.runtime_data.all_clear is False


async def test_whole_group_at_once(
    hass: HomeAssistant, hass_ws_client: WebSocketGenerator
) -> None:
    """Silent devices can be acknowledged or put aside all together."""
    entry = await setup_nudoro(hass)
    store = entry.runtime_data.store
    findings = [
        store.add(
            Finding(
                key=f"unavailable:device:{i}",
                detector="unavailable",
                category=Category.DEVICE_HEALTH,
                reason="silent",
                reason_data={"entity": f"Sensor {i}", "hours": 7},
            )
        )
        for i in range(3)
    ]
    client = await hass_ws_client(hass)
    first, *rest = (f.uid for f in findings)
    later = await ws_call(
        client, type="nudoro/snooze_many", finding_ids=[first], minutes=30
    )
    assert later["result"] == {"snoozed": [first]}
    done = await ws_call(
        client, type="nudoro/acknowledge_many", finding_ids=[*rest, "gone"]
    )
    assert done["result"] == {"acknowledged": rest}
    assert all(f.acknowledged_at is not None for f in findings[1:])
    assert findings[0].snoozed_until is not None
