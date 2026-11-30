"""Constants for the Nudoro integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

from homeassistant.const import Platform

DOMAIN: Final = "nudoro"
PLATFORMS: Final = [Platform.SENSOR]

CONF_SHADOW_MODE: Final = "shadow_mode"
CONF_DETECTORS: Final = "detectors"
CONF_WEATHER_ENTITY: Final = "weather_entity"
DEFAULT_SHADOW_MODE: Final = True

STORAGE_KEY: Final = f"{DOMAIN}.findings"
STORAGE_VERSION: Final = 1
SAVE_DELAY: Final = 10  # seconds

EVALUATION_INTERVAL: Final = timedelta(minutes=1)
WEATHER_REFRESH_INTERVAL: Final = timedelta(minutes=15)
STATE_CHANGE_COOLDOWN: Final = 2.0  # seconds

# Fired on the event bus for every new finding, for users' own automations.
EVENT_FINDING: Final = f"{DOMAIN}_finding"


def signal_updated(entry_id: str) -> str:
    """Return the dispatcher signal sent after each evaluation."""
    return f"{DOMAIN}_updated_{entry_id}"
