"""Sensors: open findings and the shadow log."""

from __future__ import annotations

from typing import Any, Final

from homeassistant.components.sensor import SensorEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .core.report import finding_summary, shadow_summary, visible_open_findings
from .runtime import NudoroConfigEntry, NudoroRuntime

PARALLEL_UPDATES = 0

MAX_LISTED: Final = 50


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NudoroConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add Nudoro's sensors."""
    runtime = entry.runtime_data
    async_add_entities([OpenFindingsSensor(runtime), ShadowLogSensor(runtime)])


class NudoroSensor(SensorEntity):
    """A sensor that refreshes after every evaluation."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, runtime: NudoroRuntime, key: str) -> None:
        """Create the sensor."""
        self.runtime = runtime
        entry_id = runtime.entry.entry_id
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            name="Nudoro",
            entry_type=DeviceEntryType.SERVICE,
        )

    async def async_added_to_hass(self) -> None:
        """Listen for evaluation results."""
        self.async_on_remove(
            async_dispatcher_connect(self.hass, self.runtime.signal, self._refresh)
        )

    @callback
    def _refresh(self) -> None:
        self.async_write_ha_state()


class OpenFindingsSensor(NudoroSensor):
    """How many findings are open right now, with the list as attribute."""

    _unrecorded_attributes = frozenset({"findings"})

    def __init__(self, runtime: NudoroRuntime) -> None:
        """Create the sensor."""
        super().__init__(runtime, "open_findings")

    @property
    def native_value(self) -> int:
        """Return the number of open findings."""
        return len(visible_open_findings(self.runtime.store))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the open findings, most important first."""
        findings = sorted(
            visible_open_findings(self.runtime.store),
            key=lambda f: f.score or 0.0,
            reverse=True,
        )
        return {
            "shadow_mode": self.runtime.shadow_mode,
            "findings": [finding_summary(f) for f in findings[:MAX_LISTED]],
        }


class ShadowLogSensor(NudoroSensor):
    """How many findings shadow mode recorded in the last seven days."""

    _unrecorded_attributes = frozenset({"entries", "by_tier", "by_detector"})

    def __init__(self, runtime: NudoroRuntime) -> None:
        """Create the sensor."""
        super().__init__(runtime, "shadow_log")

    def _summary(self) -> dict[str, Any]:
        return shadow_summary(self.runtime.store, dt_util.utcnow())

    @property
    def native_value(self) -> int:
        """Return the number of shadow findings in the period."""
        return int(self._summary()["count"])

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return counts per tier and detector and the latest entries."""
        summary = self._summary()
        return {
            "period_days": summary["period_days"],
            "by_tier": summary["by_tier"],
            "by_detector": summary["by_detector"],
            "entries": summary["entries"],
        }
