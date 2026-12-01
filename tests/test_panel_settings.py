"""Tests for the settings the panel can change: recipients, device lists and
relearning normal values after a device got a new job."""

from __future__ import annotations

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


async def test_device_lists_from_the_panel(
    hass: HomeAssistant, hass_ws_client: WebSocketGenerator
) -> None:
    """The lists show suggestions and what Nudoro already found by itself."""
    hass.states.async_set("switch.poolpumpe", "off", {"friendly_name": "Poolpumpe"})
    hass.states.async_set("switch.lampe", "off", {"friendly_name": "Lampe"})
    hass.states.async_set(
        "sensor.waschmaschine_power",
        "0",
        {
            "device_class": "power",
            "state_class": "measurement",
            "unit_of_measurement": "W",
            "friendly_name": "Waschmaschine Leistung",
        },
    )
    entry = await setup_nudoro(hass)
    client = await hass_ws_client(hass)

    devices = (await ws_call(client, type="nudoro/devices"))["result"]
    assert "ignored_entities" not in devices
    daily = devices["daily_run_entities"]
    assert daily["selected"] == []
    assert daily["candidates"][0] == {
        "entity_id": "switch.poolpumpe",
        "name": "Poolpumpe",
        "suggested": True,
    }
    assert devices["appliance_entities"]["auto"] == ["Waschmaschine Leistung"]

    response = await ws_call(
        client,
        type="nudoro/set_list",
        key="daily_run_entities",
        entity_ids=["switch.poolpumpe", "switch.lampe", "switch.poolpumpe"],
    )
    assert response["result"] == {
        "daily_run_entities": ["switch.lampe", "switch.poolpumpe"]
    }
    await hass.async_block_till_done()
    assert entry.options["daily_run_entities"] == ["switch.lampe", "switch.poolpumpe"]
    daily = (await ws_call(client, type="nudoro/devices"))["result"][
        "daily_run_entities"
    ]
    assert [e["entity_id"] for e in daily["selected"]] == [
        "switch.lampe",
        "switch.poolpumpe",
    ]
    assert all(e["entity_id"] != "switch.lampe" for e in daily["candidates"])

    await ws_call(
        client, type="nudoro/set_list", key="daily_run_entities", entity_ids=[]
    )
    await hass.async_block_till_done()
    assert "daily_run_entities" not in entry.options

    wrong = await ws_call(client, type="nudoro/set_list", key="outdoor", entity_ids=[])
    assert not wrong["success"]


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
