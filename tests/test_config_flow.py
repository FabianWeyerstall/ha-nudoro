"""Tests for the Nudoro config and options flow."""

from __future__ import annotations

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.nudoro.const import (
    CONF_DETECTORS,
    CONF_SHADOW_MODE,
    CONF_WEATHER_ENTITY,
    DOMAIN,
)
from custom_components.nudoro.core.detectors import DETECTOR_IDS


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
        {CONF_SHADOW_MODE: False, CONF_DETECTORS: ["battery_low"]},
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {CONF_SHADOW_MODE: False, CONF_DETECTORS: ["battery_low"]}
    assert entry.runtime_data.shadow_mode is False
    assert [d.id for d in entry.runtime_data.detectors] == ["battery_low"]
