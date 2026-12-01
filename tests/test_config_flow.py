"""Tests for the Nudoro config and options flow."""

from __future__ import annotations

from homeassistant import config_entries
from homeassistant.config_entries import ConfigSubentryData
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.nudoro.const import (
    CONF_ADMIN,
    CONF_CATEGORIES,
    CONF_DAILY_BUDGET,
    CONF_DETECTORS,
    CONF_DIGEST_TIME,
    CONF_NOTIFY_SERVICE,
    CONF_PERSON,
    CONF_QUIET_END,
    CONF_QUIET_START,
    CONF_SHADOW_MODE,
    CONF_WEATHER_ENTITY,
    DOMAIN,
    SUBENTRY_RECIPIENT,
)
from custom_components.nudoro.core.detectors import DETECTOR_IDS
from custom_components.nudoro.core.models import Category

DELIVERY_DEFAULTS = {
    CONF_DIGEST_TIME: "19:00:00",
    CONF_QUIET_START: "22:00:00",
    CONF_QUIET_END: "07:00:00",
    CONF_DAILY_BUDGET: 5,
}


def _register_phone(hass: HomeAssistant, name: str = "mobile_app_pixel") -> None:
    async def _noop(call: ServiceCall) -> None:
        return None

    hass.services.async_register("notify", name, _noop)


async def test_user_flow_creates_entry_in_shadow_mode(hass: HomeAssistant) -> None:
    """Setting up Nudoro creates one entry with all detectors in shadow mode."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Nudoro"
    assert result["options"] == {
        CONF_SHADOW_MODE: True,
        CONF_DETECTORS: list(DETECTOR_IDS),
        **DELIVERY_DEFAULTS,
    }


async def test_user_flow_with_weather_entity(hass: HomeAssistant) -> None:
    """A chosen weather entity ends up in the options."""
    hass.states.async_set("weather.home", "sunny")
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_WEATHER_ENTITY: "weather.home"}
    )
    await hass.async_block_till_done()
    assert result["options"][CONF_WEATHER_ENTITY] == "weather.home"


async def test_only_one_instance(hass: HomeAssistant) -> None:
    """A second setup is refused."""
    MockConfigEntry(domain=DOMAIN, options={CONF_SHADOW_MODE: True}).add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "single_instance_allowed"


async def test_options_flow(hass: HomeAssistant) -> None:
    """The options flow switches shadow mode and detectors; the entry reloads."""
    entry = MockConfigEntry(domain=DOMAIN, options={CONF_SHADOW_MODE: True})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.shadow_mode is True
    assert [d.id for d in entry.runtime_data.detectors] == list(DETECTOR_IDS)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_SHADOW_MODE: False,
            CONF_DETECTORS: ["battery_low"],
            "delivery": {
                CONF_DIGEST_TIME: "18:30:00",
                CONF_QUIET_START: "23:00:00",
                CONF_QUIET_END: "06:30:00",
                CONF_DAILY_BUDGET: 3.0,
            },
            "devices": {
                "outdoor_entity": "sensor.aussentemperatur",
                "daily_run_entities": ["switch.pool_pump"],
                "ignored_entities": ["sensor.noisy"],
                "appliance_entities": [],
            },
        },
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_DETECTORS] == ["battery_low"]
    assert entry.options[CONF_DAILY_BUDGET] == 3
    assert entry.options["outdoor_entity"] == "sensor.aussentemperatur"
    # Empty lists are not stored; sections are stored flat.
    assert "appliance_entities" not in entry.options
    assert "devices" not in entry.options
    runtime = entry.runtime_data
    assert runtime.shadow_mode is False
    assert [d.id for d in runtime.detectors] == ["battery_low"]
    assert runtime.rules.digest_time.isoformat() == "18:30:00"
    assert runtime.rules.quiet_start.isoformat() == "23:00:00"
    assert runtime.rules.daily_budget == 3
    # Devices chosen in the options work like labels.
    assert runtime.extra_labels["switch.pool_pump"] == frozenset({"nudoro_daily_run"})
    assert runtime.extra_labels["sensor.noisy"] == frozenset({"nudoro_ignore"})
    assert runtime.baseline.configured_outdoor == "sensor.aussentemperatur"


async def test_options_suggest_the_outdoor_thermometer(hass: HomeAssistant) -> None:
    """The form proposes the thermometer Nudoro found; saving confirms it."""
    hass.states.async_set(
        "sensor.aussentemperatur",
        "4",
        {
            "device_class": "temperature",
            "state_class": "measurement",
            "friendly_name": "Außentemperatur",
        },
    )
    hass.states.async_set(
        "sensor.wohnzimmer_temperatur",
        "21",
        {"device_class": "temperature", "state_class": "measurement"},
    )
    entry = MockConfigEntry(domain=DOMAIN, options={CONF_SHADOW_MODE: True})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    candidates = entry.runtime_data.outdoor_candidates()
    assert candidates[0] == {
        "entity_id": "sensor.aussentemperatur",
        "name": "Außentemperatur",
        "suggested": True,
    }
    assert candidates[1]["suggested"] is False

    result = await hass.config_entries.options.async_init(entry.entry_id)
    schema = result["data_schema"].schema
    devices = next(value for key, value in schema.items() if key == "devices")
    outdoor = next(key for key in devices.schema.schema if key == "outdoor_entity")
    assert outdoor.description["suggested_value"] == "sensor.aussentemperatur"


async def test_old_entries_get_the_baseline_detector(hass: HomeAssistant) -> None:
    """Entries from before 0.4 have the new detector switched on."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        options={CONF_SHADOW_MODE: True, CONF_DETECTORS: ["battery_low"]},
        minor_version=1,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert entry.minor_version == 5
    assert entry.options[CONF_DETECTORS] == [
        "battery_low",
        "baseline",
        "appliance_done",
        "expected_run_missing",
        "stale",
        "heating_window",
        "heating_ineffective",
        "safety_alarm",
        "motion_away",
        "cooling_continuous",
    ]


async def test_entries_from_0_4_get_only_the_newer_detectors(
    hass: HomeAssistant,
) -> None:
    """A detector the user switched off in 0.4 stays off."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        options={CONF_SHADOW_MODE: True, CONF_DETECTORS: ["battery_low"]},
        minor_version=2,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert entry.options[CONF_DETECTORS] == [
        "battery_low",
        "stale",
        "heating_window",
        "heating_ineffective",
        "safety_alarm",
        "motion_away",
        "cooling_continuous",
    ]


async def test_add_and_edit_recipient(hass: HomeAssistant) -> None:
    """Recipients are subentries; the first one is suggested as admin."""
    _register_phone(hass)
    hass.states.async_set("person.fabian", "home", {"friendly_name": "Fabian"})
    entry = MockConfigEntry(domain=DOMAIN, options={CONF_SHADOW_MODE: True})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)

    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, SUBENTRY_RECIPIENT),
        context={"source": config_entries.SOURCE_USER},
    )
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {
            "name": "Fabian",
            CONF_NOTIFY_SERVICE: "notify.mobile_app_pixel",
            CONF_PERSON: "person.fabian",
            CONF_ADMIN: True,
            CONF_CATEGORIES: [],
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    recipients = entry.runtime_data.recipients
    assert len(recipients) == 1
    assert recipients[0].name == "Fabian"
    assert recipients[0].notify_service == "mobile_app_pixel"
    assert recipients[0].admin is True
    assert recipients[0].person_entity == "person.fabian"

    subentry_id = recipients[0].id
    result = await entry.start_subentry_reconfigure_flow(hass, subentry_id)
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {
            "name": "Fabian",
            CONF_NOTIFY_SERVICE: "mobile_app_pixel",
            CONF_ADMIN: False,
            CONF_CATEGORIES: [Category.SECURITY.value],
        },
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    recipient = entry.runtime_data.recipients[0]
    assert recipient.admin is False
    assert recipient.categories == frozenset({Category.SECURITY})
    assert recipient.person_entity is None


async def test_recipient_needs_an_existing_service(hass: HomeAssistant) -> None:
    """An unknown notify service is refused."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        options={CONF_SHADOW_MODE: True},
        subentries_data=[
            ConfigSubentryData(
                data={CONF_NOTIFY_SERVICE: "gone", CONF_ADMIN: True},
                subentry_type=SUBENTRY_RECIPIENT,
                title="Old phone",
                unique_id=None,
            )
        ],
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, SUBENTRY_RECIPIENT),
        context={"source": config_entries.SOURCE_USER},
    )
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {
            "name": "Ghost",
            CONF_NOTIFY_SERVICE: "mobile_app_ghost",
            CONF_ADMIN: False,
            CONF_CATEGORIES: [],
        },
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_NOTIFY_SERVICE: "unknown_service"}
