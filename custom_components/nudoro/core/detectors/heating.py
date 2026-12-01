"""Heating detectors that need no setup: they use thermostats and areas.

- A thermostat heats while a window in the same area has been open a while.
- A thermostat has been heating for hours, but the room does not get warmer.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Final

from ..models import Category, Finding
from ..snapshot import EntitySnapshot, HouseSnapshot, is_excluded
from .base import entity_finding
from .openings import open_openings

_HEATING_MODES: Final = frozenset({"heat", "heat_cool", "auto"})


def _number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def is_heating(climate: EntitySnapshot) -> bool:
    """Return whether a thermostat is heating right now.

    The ``hvac_action`` attribute says so directly. Without it, a heating
    mode with the room more than half a degree below target counts.
    """
    action = climate.extra.get("hvac_action")
    if action is not None:
        return action == "heating"
    if climate.state not in _HEATING_MODES:
        return False
    current = _number(climate.extra.get("current_temperature"))
    target = _number(climate.extra.get("temperature"))
    return current is not None and target is not None and current < target - 0.5


def thermostats(snapshot: HouseSnapshot) -> list[EntitySnapshot]:
    """Return the climate entities that are not ignored."""
    return [
        entity
        for entity in snapshot.entities
        if entity.domain == "climate"
        and not is_excluded(entity, "thermostats")
        and entity.available
    ]


@dataclass(frozen=True)
class HeatingWindowDetector:
    """Reports a thermostat that heats while a window in its area is open."""

    id: str = "heating_window"
    open_for: timedelta = timedelta(minutes=10)

    def evaluate(
        self, snapshot: HouseSnapshot, open_keys: frozenset[str]
    ) -> list[Finding]:
        """Return one finding per heating thermostat with an open window."""
        windows_by_area: dict[str, list[EntitySnapshot]] = {}
        for entity, kind in open_openings(snapshot):
            if kind != "window" or entity.area is None:
                continue
            if entity.unchanged_for(snapshot.now) < self.open_for:
                continue
            windows_by_area.setdefault(entity.area, []).append(entity)
        findings: list[Finding] = []
        for climate in thermostats(snapshot):
            if climate.area is None or not is_heating(climate):
                continue
            windows = windows_by_area.get(climate.area)
            if not windows:
                continue
            window = max(windows, key=lambda w: w.unchanged_for(snapshot.now))
            minutes = int(window.unchanged_for(snapshot.now).total_seconds() // 60)
            finding = entity_finding(
                self.id,
                climate,
                category=Category.ENERGY,
                reason=(
                    f"{climate.area}: heating while {window.display_name} "
                    f"has been open for {minutes} min"
                ),
                reason_data={
                    "area": climate.area,
                    "window": window.display_name,
                    "minutes": minutes,
                },
                urgency=0.5,
                importance=0.5,
                detected_at=snapshot.now,
            )
            finding.entity_ids = (climate.entity_id, window.entity_id)
            findings.append(finding)
        return findings


@dataclass
class _Heating:
    since: datetime
    start_temperature: float


@dataclass
class HeatingIneffectiveDetector:
    """Reports a thermostat that heats for hours without warming the room.

    Typical causes are a stuck valve, air in the radiator, a cold heating
    circuit or a window nobody knows is open. The finding needs ``after`` of
    continuous heating with the room at least one degree below target and
    less than ``min_rise`` warmer than when heating started.
    """

    id: str = "heating_ineffective"
    after: timedelta = timedelta(hours=2)
    min_rise: float = 0.3
    _heating: dict[str, _Heating] = field(default_factory=dict, repr=False)

    def evaluate(
        self, snapshot: HouseSnapshot, open_keys: frozenset[str]
    ) -> list[Finding]:
        """Return a finding for every thermostat that heats in vain."""
        findings: list[Finding] = []
        seen: set[str] = set()
        for climate in thermostats(snapshot):
            current = _number(climate.extra.get("current_temperature"))
            target = _number(climate.extra.get("temperature"))
            if current is None or not is_heating(climate):
                continue
            seen.add(climate.entity_id)
            state = self._heating.get(climate.entity_id)
            if state is None:
                self._heating[climate.entity_id] = _Heating(snapshot.now, current)
                continue
            heating_for = snapshot.now - state.since
            if heating_for < self.after:
                continue
            if current - state.start_temperature >= self.min_rise:
                continue
            if target is not None and current > target - 1.0:
                continue
            hours = int(heating_for.total_seconds() // 3600)
            name = climate.area or climate.display_name
            findings.append(
                entity_finding(
                    self.id,
                    climate,
                    category=Category.HOUSEHOLD,
                    reason=(
                        f"{name}: heating for {hours} h, but the room stays at "
                        f"{current:g} °C"
                    ),
                    reason_data={
                        "hours": hours,
                        "current": current,
                        "target": target,
                    },
                    urgency=0.4,
                    importance=0.6,
                    detected_at=snapshot.now,
                    name=name,
                )
            )
        # Forget thermostats that stopped heating: the next run starts fresh.
        for entity_id in set(self._heating) - seen:
            del self._heating[entity_id]
        return findings
