"""Nudoro: a proactive attention layer for Home Assistant.

Nudoro decides what is worth telling the people in a home, when and through
which channel. The decision logic lives in the ``core`` package, which has no
Home Assistant dependency. This module is the thin Home Assistant layer.
"""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import CONF_SHADOW_MODE, DEFAULT_SHADOW_MODE
from .core.policy import SafetyPolicy


@dataclass
class NudoroRuntimeData:
    """Objects that live as long as the config entry is loaded."""

    shadow_mode: bool
    policy: SafetyPolicy


type NudoroConfigEntry = ConfigEntry[NudoroRuntimeData]


async def async_setup_entry(hass: HomeAssistant, entry: NudoroConfigEntry) -> bool:
    """Set up Nudoro from a config entry."""
    entry.runtime_data = NudoroRuntimeData(
        shadow_mode=entry.options.get(CONF_SHADOW_MODE, DEFAULT_SHADOW_MODE),
        policy=SafetyPolicy(),
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: NudoroConfigEntry) -> bool:
    """Unload a config entry."""
    return True
