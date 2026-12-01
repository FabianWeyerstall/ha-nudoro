"""Nudoro: a proactive attention layer for Home Assistant.

Nudoro decides what is worth telling the people in a home, when and through
which channel. The decision logic lives in the ``core`` package, which has no
Home Assistant dependency. This module is the thin Home Assistant layer.
"""

from __future__ import annotations

import logging

from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import CONF_DETECTORS, DOMAIN, PLATFORMS
from .core.detectors import DETECTOR_IDS
from .llm_api import async_register_llm_api
from .panel import async_register_panel, async_unregister_panel
from .runtime import NudoroConfigEntry, NudoroRuntime
from .services import async_register_services
from .websocket import async_register_websocket_commands

__all__ = ["NudoroConfigEntry", "NudoroRuntime"]

_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

# Detectors added after the first release, by the minor version of the entry
# that introduced them. Existing setups get them switched on.
NEW_DETECTORS = {
    2: ("baseline", "appliance_done", "expected_run_missing"),
    3: ("stale",),
    4: ("heating_window", "heating_ineffective"),
    5: ("safety_alarm", "motion_away", "cooling_continuous"),
}


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the actions, which work as soon as an entry is loaded."""
    async_register_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: NudoroConfigEntry) -> bool:
    """Set up Nudoro from a config entry."""
    runtime = NudoroRuntime(hass, entry)
    entry.runtime_data = runtime
    await runtime.async_start()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    async_register_websocket_commands(hass)
    await async_register_panel(hass)
    entry.async_on_unload(async_register_llm_api(hass))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: NudoroConfigEntry) -> bool:
    """Unload a config entry and save the findings."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        async_unregister_panel(hass)
        await entry.runtime_data.async_stop()
    return unloaded


async def async_migrate_entry(hass: HomeAssistant, entry: NudoroConfigEntry) -> bool:
    """Bring older entries up to date."""
    if entry.version > 1:
        return False
    for minor_version, new in sorted(NEW_DETECTORS.items()):
        if entry.minor_version >= minor_version:
            continue
        # New detectors are switched on for existing setups too, like a
        # fresh install would have them.
        options = dict(entry.options)
        detectors = list(options.get(CONF_DETECTORS, DETECTOR_IDS))
        detectors += [d for d in new if d not in detectors]
        options[CONF_DETECTORS] = detectors
        hass.config_entries.async_update_entry(
            entry, options=options, minor_version=minor_version
        )
        _LOGGER.info("Nudoro settings migrated: %s switched on", ", ".join(new))
    return True
