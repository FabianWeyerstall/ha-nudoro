"""Nudoro: a proactive attention layer for Home Assistant.

Nudoro decides what is worth telling the people in a home, when and through
which channel. The decision logic lives in the ``core`` package, which has no
Home Assistant dependency. This module is the thin Home Assistant layer.
"""

from __future__ import annotations

from homeassistant.core import HomeAssistant

from .const import PLATFORMS
from .runtime import NudoroConfigEntry, NudoroRuntime

__all__ = ["NudoroConfigEntry", "NudoroRuntime"]


async def async_setup_entry(hass: HomeAssistant, entry: NudoroConfigEntry) -> bool:
    """Set up Nudoro from a config entry."""
    runtime = NudoroRuntime(hass, entry)
    entry.runtime_data = runtime
    await runtime.async_start()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: NudoroConfigEntry) -> bool:
    """Unload a config entry and save the findings."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.async_stop()
    return unloaded
