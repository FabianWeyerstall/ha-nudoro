"""Detectors for the state of devices: batteries and availability."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from typing import Final

from ..models import Category, Finding
from ..snapshot import HouseSnapshot
from .base import entity_finding

# Sensors whose failure can hide danger: they matter more when they go silent.
SAFETY_DEVICE_CLASSES: Final = frozenset(
    {"moisture", "smoke", "gas", "carbon_monoxide", "safety"}
)
_WATCHED_BINARY_SENSOR_CLASSES: Final = SAFETY_DEVICE_CLASSES | {
    "window",
    "door",
    "garage_door",
    "motion",
    "occupancy",
    "presence",
}
_WATCHED_SENSOR_CLASSES: Final = frozenset({"temperature", "humidity", "battery"})
_WATCHED_COVER_CLASSES: Final = frozenset({"garage", "gate", "door"})


@dataclass(frozen=True)
class BatteryLowDetector:
    """A device's battery is running low."""

    id: str = "battery_low"
    threshold: float = 15.0
    # An open finding stays open until the level rises this much above the
    # threshold, so a value wobbling around 15 % does not report again and again.
    hysteresis: float = 5.0

    def evaluate(
        self, snapshot: HouseSnapshot, open_keys: frozenset[str]
    ) -> list[Finding]:
        """Report battery sensors below the threshold and low-battery flags."""
        findings: list[Finding] = []
        for entity in snapshot.relevant(["sensor"], ["battery"]):
            level = entity.numeric
            if level is None:
                continue
            key = f"{self.id}:{entity.entity_id}"
            limit = self.threshold + (self.hysteresis if key in open_keys else 0.0)
            if level >= limit:
                continue
            findings.append(
                entity_finding(
                    self.id,
                    entity,
                    category=Category.DEVICE_HEALTH,
                    reason=f"{entity.display_name} is at {level:.0f} %",
                    reason_data={"level": round(level)},
                    urgency=0.1 + 0.2 * max(0.0, 1.0 - level / self.threshold),
                    importance=0.4,
                    detected_at=snapshot.now,
                )
            )
        for entity in snapshot.relevant(["binary_sensor"], ["battery"]):
            if entity.state != "on":
                continue
            findings.append(
                entity_finding(
                    self.id,
                    entity,
                    category=Category.DEVICE_HEALTH,
                    reason=f"{entity.display_name} reports a low battery",
                    reason_data={},
                    urgency=0.2,
                    importance=0.4,
                    detected_at=snapshot.now,
                )
            )
        return findings


@dataclass(frozen=True)
class UnavailableDetector:
    """A watched device has stopped reporting for a long time."""

    id: str = "unavailable"
    threshold: timedelta = timedelta(hours=6)

    def evaluate(
        self, snapshot: HouseSnapshot, open_keys: frozenset[str]
    ) -> list[Finding]:
        """Report watched entities that have been unavailable past the threshold."""
        watched = [
            *snapshot.relevant(["binary_sensor"], _WATCHED_BINARY_SENSOR_CLASSES),
            *snapshot.relevant(["sensor"], _WATCHED_SENSOR_CLASSES),
            *snapshot.relevant(["cover"], _WATCHED_COVER_CLASSES),
            *snapshot.relevant(["lock"]),
        ]
        findings: list[Finding] = []
        for entity in watched:
            if entity.available:
                continue
            elapsed = entity.unchanged_for(snapshot.now)
            if elapsed < self.threshold:
                continue
            hours = int(elapsed.total_seconds() // 3600)
            critical_role = (
                entity.domain == "lock" or entity.device_class in SAFETY_DEVICE_CLASSES
            )
            findings.append(
                entity_finding(
                    self.id,
                    entity,
                    category=Category.DEVICE_HEALTH,
                    reason=f"{entity.display_name} has been unavailable for {hours} h",
                    reason_data={"hours": hours},
                    urgency=0.5 if critical_role else 0.3,
                    importance=0.9 if critical_role else 0.4,
                    detected_at=snapshot.now,
                )
            )
        return findings
