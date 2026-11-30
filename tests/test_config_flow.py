"""Tests for the Nudoro config and options flow."""

from __future__ import annotations

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.nudoro.const import CONF_SHADOW_MODE, DOMAIN


async def test_user_flow_creates_entry_in_shadow_mode(hass: HomeAssistant) -> None:
    """Setting up Nudoro creates one entry that starts in shadow mode."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Nudoro"
    assert result["options"] == {CONF_SHADOW_MODE: True}


async def test_only_one_instance(hass: HomeAssistant) -> None:
    """A second setup is refused."""
    MockConfigEntry(domain=DOMAIN, options={CONF_SHADOW_MODE: True}).add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "single_instance_allowed"


async def test_options_flow_turns_shadow_mode_off(hass: HomeAssistant) -> None:
    """The options flow switches shadow mode and the entry picks it up."""
    entry = MockConfigEntry(domain=DOMAIN, options={CONF_SHADOW_MODE: True})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.shadow_mode is True

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_SHADOW_MODE: False}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {CONF_SHADOW_MODE: False}
    assert entry.runtime_data.shadow_mode is False
