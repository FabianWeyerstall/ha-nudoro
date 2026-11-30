"""Tests for setting up and unloading Nudoro."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.nudoro.const import CONF_SHADOW_MODE, DOMAIN
from custom_components.nudoro.core.policy import SafetyPolicy


async def test_setup_and_unload(hass: HomeAssistant) -> None:
    """The entry loads with the safety policy in place and unloads cleanly."""
    entry = MockConfigEntry(domain=DOMAIN, options={CONF_SHADOW_MODE: True})
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert entry.runtime_data.shadow_mode is True
    assert isinstance(entry.runtime_data.policy, SafetyPolicy)

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_shadow_mode_defaults_to_on(hass: HomeAssistant) -> None:
    """Without stored options, Nudoro stays in shadow mode."""
    entry = MockConfigEntry(domain=DOMAIN)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.shadow_mode is True
