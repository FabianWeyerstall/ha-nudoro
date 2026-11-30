"""Diagnostics: everything needed to understand why Nudoro said what it said."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .core.report import shadow_summary
from .runtime import NudoroConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: NudoroConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for the config entry."""
    runtime = entry.runtime_data
    rain = runtime.rain_expected_in
    return {
        "options": dict(entry.options),
        "detectors": [detector.id for detector in runtime.detectors],
        "last_run": None if runtime.last_run is None else runtime.last_run.isoformat(),
        "rain_expected_in_minutes": None if rain is None else rain.total_seconds() / 60,
        "shadow_summary": shadow_summary(runtime.store, dt_util.utcnow()),
        "baseline": runtime.baseline.status(),
        "delivery": runtime.delivery_status(),
        "store": runtime.store.to_dict(),
    }
