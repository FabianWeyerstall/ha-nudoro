"""Security detectors that need no setup.

- A leak, smoke, gas, carbon monoxide or heat sensor raises the alarm.
- Motion inside while nobody is home.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from typing import Final

from ..baseline import is_outside
from ..models import Category, Finding, Severity
from ..snapshot import EntitySnapshot, HouseSnapshot, is_excluded
from .base import entity_finding
from .device_health import SAFETY_DEVICE_CLASSES

ALARM_DEVICE_CLASSES: Final = SAFETY_DEVICE_CLASSES | {"heat"}
_MOTION_CLASSES: Final = frozenset({"motion", "occupancy", "presence"})
# Added by hand in the panel: a sensor Nudoro did not recognise.
ALARM_LABEL: Final = "nudoro_alarm"
MOTION_LABEL: Final = "nudoro_motion"
# Weather stations report rain as "moisture" too. That is weather, not a leak.
_RAIN_PARTS: Final = (
    "regen",
    "regnerisch",
    "rain",
    "niederschlag",
    "precipitation",
    "wetter",
    "weather",
)


def is_rain_sensor(entity: EntitySnapshot) -> bool:
    """Return whether a moisture sensor reports rain rather than a leak."""
    if entity.device_class != "moisture":
        return False
    text = f"{entity.entity_id} {entity.name} {entity.device_name or ''}".lower()
    return is_outside(entity) or any(part in text for part in _RAIN_PARTS)


# Camera motion is mostly outdoors and full of false alarms.
_CAMERA_PARTS: Final = ("camera", "kamera", "cam_", "_cam", "doorbell", "klingel")


def is_alarm_sensor(entity: EntitySnapshot) -> bool:
    """Return whether a binary sensor raises a safety alarm when on."""
    if entity.domain != "binary_sensor" or is_excluded(entity, "alarms"):
        return False
    if ALARM_LABEL in entity.labels:
        return True
    return entity.device_class in ALARM_DEVICE_CLASSES and not is_rain_sensor(entity)


def alarm_sensors(snapshot: HouseSnapshot) -> list[EntitySnapshot]:
    """Return the leak, smoke, gas, CO and heat sensors."""
    return [entity for entity in snapshot.entities if is_alarm_sensor(entity)]


def is_motion_sensor(entity: EntitySnapshot) -> bool:
    """Return whether a binary sensor reports motion inside the home."""
    if entity.domain != "binary_sensor" or is_excluded(entity, "motion"):
        return False
    if MOTION_LABEL in entity.labels:
        return True
    return (
        entity.device_class in _MOTION_CLASSES
        and not is_outside(entity)
        and not any(part in entity.entity_id for part in _CAMERA_PARTS)
    )


def motion_sensors(snapshot: HouseSnapshot) -> list[EntitySnapshot]:
    """Return the indoor motion and presence sensors."""
    return [entity for entity in snapshot.entities if is_motion_sensor(entity)]


@dataclass(frozen=True)
class SafetyAlarmDetector:
    """Reports every safety sensor that is raising the alarm.

    These findings are critical: they come through quiet hours and the daily
    budget and reach every admin, whatever categories they chose.
    """

    id: str = "safety_alarm"

    def evaluate(
        self, snapshot: HouseSnapshot, open_keys: frozenset[str]
    ) -> list[Finding]:
        """Return a critical finding for every sensor in alarm."""
        findings: list[Finding] = []
        for entity in alarm_sensors(snapshot):
            if entity.state != "on":
                continue
            kind = entity.device_class or "safety"
            finding = entity_finding(
                self.id,
                entity,
                category=Category.SECURITY,
                reason=f"Alarm: {entity.display_name} ({kind})",
                reason_data={"kind": kind, "area": entity.area},
                urgency=1.0,
                importance=1.0,
                detected_at=entity.last_changed,
            )
            finding.severity = Severity.CRITICAL
            findings.append(finding)
        return findings


@dataclass(frozen=True)
class MotionWhileAwayDetector:
    """Reports motion inside the home while every person is away.

    Outdoor sensors (by name or area) stay out: cats and hedgehogs. The
    finding stays open for ``linger`` after the last motion so it is not
    lost between two evaluations.
    """

    id: str = "motion_away"
    linger: timedelta = timedelta(minutes=15)

    def evaluate(
        self, snapshot: HouseSnapshot, open_keys: frozenset[str]
    ) -> list[Finding]:
        """Return one finding per motion sensor that saw something."""
        if not snapshot.nobody_home:
            return []
        findings: list[Finding] = []
        for entity in motion_sensors(snapshot):
            if entity.state != "on" and (
                entity.state != "off"
                or entity.unchanged_for(snapshot.now) > self.linger
            ):
                continue
            if (
                entity.state == "off"
                and f"{self.id}:{entity.entity_id}" not in open_keys
            ):
                # Motion that ended before Nudoro saw it is not reported late.
                continue
            findings.append(
                entity_finding(
                    self.id,
                    entity,
                    category=Category.SECURITY,
                    reason=f"Nobody is home, but {entity.display_name} saw motion",
                    reason_data={"area": entity.area},
                    urgency=0.8,
                    importance=0.8,
                    detected_at=snapshot.now,
                )
            )
        return findings
