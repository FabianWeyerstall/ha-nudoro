"""End-to-end tests of the running integration inside Home Assistant."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.helpers import entity_registry as er, label_registry as lr
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
    async_fire_time_changed,
)

from custom_components.nudoro.const import (
    CONF_DETECTORS,
    CONF_SHADOW_MODE,
    CONF_WEATHER_ENTITY,
    DOMAIN,
    EVENT_FINDING,
    STORAGE_KEY,
)
from custom_components.nudoro.core.detectors import DETECTOR_IDS
from custom_components.nudoro.diagnostics import async_get_config_entry_diagnostics

DOOR = "binary_sensor.front_door"
WINDOW = "binary_sensor.bathroom_window"


async def setup_nudoro(hass: HomeAssistant, **options: Any) -> MockConfigEntry:
    """Set up Nudoro with all detectors in shadow mode, plus overrides."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        options={
            CONF_SHADOW_MODE: True,
            CONF_DETECTORS: list(DETECTOR_IDS),
            **options,
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def sensor_state(hass: HomeAssistant, entry: MockConfigEntry, key: str) -> Any:
    """Return the state object of one of Nudoro's sensors."""
    entity_id = er.async_get(hass).async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_{key}"
    )
    assert entity_id is not None
    return hass.states.get(entity_id)


def set_door(hass: HomeAssistant, state: str) -> None:
    """Set the front door contact."""
    hass.states.async_set(
        DOOR, state, {"device_class": "door", "friendly_name": "Front door"}
    )


async def test_open_door_while_away(hass: HomeAssistant) -> None:
    """Everyone away with the door open: a shadow finding, a sensor, an event."""
    events = async_capture_events(hass, EVENT_FINDING)
    hass.states.async_set("person.fabian", "not_home")
    set_door(hass, "on")

    entry = await setup_nudoro(hass)

    open_findings = sensor_state(hass, entry, "open_findings")
    assert open_findings.state == "1"
    [finding] = open_findings.attributes["findings"]
    assert finding["key"] == f"nobody_home_open:{DOOR}"
    assert finding["shadow"] is True
    assert finding["reason"] == "Nobody is home and Front door is open"

    shadow_log = sensor_state(hass, entry, "shadow_log")
    assert shadow_log.state == "1"
    assert shadow_log.attributes["by_detector"] == {"nobody_home_open": 1}

    assert len(events) == 1
    assert events[0].data["key"] == f"nobody_home_open:{DOOR}"
    assert events[0].data["shadow"] is True


async def test_closing_the_door_closes_the_finding(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """A state change triggers a debounced evaluation that closes the finding."""
    hass.states.async_set("person.fabian", "not_home")
    set_door(hass, "on")
    entry = await setup_nudoro(hass)
    assert sensor_state(hass, entry, "open_findings").state == "1"

    set_door(hass, "off")
    freezer.tick(timedelta(seconds=3))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()

    assert sensor_state(hass, entry, "open_findings").state == "0"
    # The shadow log still remembers it, now with a closing time.
    [entry_log] = sensor_state(hass, entry, "shadow_log").attributes["entries"]
    assert entry_log["closed_at"] is not None


async def test_door_open_too_long_found_by_interval(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """The minute timer notices a door that stayed open past its limit."""
    hass.states.async_set("person.fabian", "home")
    set_door(hass, "on")
    entry = await setup_nudoro(hass)
    assert sensor_state(hass, entry, "open_findings").state == "0"

    freezer.tick(timedelta(minutes=16))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()

    [finding] = sensor_state(hass, entry, "open_findings").attributes["findings"]
    assert finding["key"] == f"open_too_long:{DOOR}"
    assert finding["category"] == "security"


async def test_window_before_rain(hass: HomeAssistant) -> None:
    """With an hourly forecast showing rain, an open window is reported."""
    now = dt_util.utcnow()

    async def get_forecasts(call: ServiceCall) -> dict[str, Any]:
        entity_id = call.data["entity_id"]
        return {
            entity_id: {
                "forecast": [
                    {"datetime": now.isoformat(), "condition": "cloudy"},
                    {
                        "datetime": (now + timedelta(minutes=30)).isoformat(),
                        "condition": "rainy",
                    },
                ]
            }
        }

    hass.services.async_register(
        "weather",
        "get_forecasts",
        get_forecasts,
        supports_response=SupportsResponse.ONLY,
    )
    hass.states.async_set("weather.home", "cloudy")
    hass.states.async_set(
        WINDOW, "on", {"device_class": "window", "friendly_name": "Bathroom window"}
    )

    entry = await setup_nudoro(hass, **{CONF_WEATHER_ENTITY: "weather.home"})

    findings = sensor_state(hass, entry, "open_findings").attributes["findings"]
    assert [f["key"] for f in findings] == [f"window_rain:{WINDOW}"]
    assert entry.runtime_data.rain_expected_in is not None


async def test_missing_weather_service_is_harmless(hass: HomeAssistant) -> None:
    """A weather entity without forecasts means no rain known, not an error."""
    hass.states.async_set("weather.home", "sunny")
    hass.states.async_set(WINDOW, "on", {"device_class": "window"})
    entry = await setup_nudoro(hass, **{CONF_WEATHER_ENTITY: "weather.home"})
    assert entry.runtime_data.rain_expected_in is None
    assert sensor_state(hass, entry, "open_findings").state == "0"


async def test_ignore_label(hass: HomeAssistant) -> None:
    """An entity labelled nudoro_ignore is never looked at."""
    label = lr.async_get(hass).async_create("nudoro_ignore")
    registry_entry = er.async_get(hass).async_get_or_create(
        "binary_sensor", "test", "door-1", suggested_object_id="front_door"
    )
    er.async_get(hass).async_update_entity(
        registry_entry.entity_id, labels={label.label_id}
    )
    hass.states.async_set("person.fabian", "not_home")
    set_door(hass, "on")
    entry = await setup_nudoro(hass)
    assert sensor_state(hass, entry, "open_findings").state == "0"


async def test_findings_survive_a_restart(
    hass: HomeAssistant, hass_storage: dict[str, Any]
) -> None:
    """Findings are saved on unload and loaded again on setup."""
    hass.states.async_set("person.fabian", "not_home")
    set_door(hass, "on")
    entry = await setup_nudoro(hass)

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    stored = hass_storage[STORAGE_KEY]["data"]["findings"]
    assert [f["key"] for f in stored] == [f"nobody_home_open:{DOOR}"]

    events = async_capture_events(hass, EVENT_FINDING)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    # Same situation, already known: no second finding, no second event.
    assert len(entry.runtime_data.store) == 1
    assert events == []


async def test_diagnostics(hass: HomeAssistant) -> None:
    """Diagnostics show options, detectors and the stored findings."""
    hass.states.async_set("person.fabian", "not_home")
    set_door(hass, "on")
    entry = await setup_nudoro(hass)
    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostics["detectors"] == list(DETECTOR_IDS)
    assert diagnostics["shadow_summary"]["count"] == 1
    assert len(diagnostics["store"]["findings"]) == 1
    assert diagnostics["last_run"] is not None
