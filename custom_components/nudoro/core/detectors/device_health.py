"""Detectors for the state of devices: batteries and availability."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
import re
from typing import Final

from ..models import Category, Finding
from ..snapshot import EntitySnapshot, HouseSnapshot, is_excluded
from .base import entity_finding

# Integrations whose batteries belong to phones, watches and tablets.
RECHARGEABLE_PLATFORMS: Final = frozenset({"mobile_app", "icloud", "icloud3"})

# A device that also has one of these is charged, not fitted with a cell:
# home batteries, inverters, cars, phones, robot vacuums with charging flags.
_CHARGED_DEVICE_SIGNS: Final = frozenset(
    {"battery_charging", "power", "energy", "energy_storage"}
)

# "State of charge" in names or entity IDs marks energy storage.
_STATE_OF_CHARGE = re.compile(
    r"(?<![a-z0-9])(soc|state[ _]of[ _]charge|ladezustand)(?![a-z0-9])"
)


def is_rechargeable(entity: EntitySnapshot, snapshot: HouseSnapshot) -> bool:
    """Return whether a battery is charged regularly instead of replaced.

    A phone at 10 % or an empty home battery at night is normal operation,
    not a finding.
    """
    if entity.platform in RECHARGEABLE_PLATFORMS:
        return True
    if _STATE_OF_CHARGE.search(f"{entity.entity_id} {entity.name}".lower()):
        return True
    return any(
        other.entity_id != entity.entity_id
        and other.device_class in _CHARGED_DEVICE_SIGNS
        for other in snapshot.device_entities(entity.device_id)
    )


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
# Battery sensors are not watched: phones and trackers drop out all the time,
# and the device's main sensor already shows when it is gone.
_WATCHED_SENSOR_CLASSES: Final = frozenset({"temperature", "humidity"})
_WATCHED_COVER_CLASSES: Final = frozenset({"garage", "gate", "door"})


def battery_sensors(snapshot: HouseSnapshot) -> list[EntitySnapshot]:
    """Return the battery sensors of replaceable batteries."""
    return [
        entity
        for entity in snapshot.entities
        if entity.domain in ("sensor", "binary_sensor")
        and entity.device_class == "battery"
        and not is_excluded(entity, "batteries")
        and (entity.domain == "binary_sensor" or entity.unit in (None, "%"))
        and not is_rechargeable(entity, snapshot)
    ]


def availability_watched(snapshot: HouseSnapshot) -> list[EntitySnapshot]:
    """Return the devices that must keep reporting."""
    return [
        entity
        for entity in (
            *snapshot.relevant(["binary_sensor"], _WATCHED_BINARY_SENSOR_CLASSES),
            *snapshot.relevant(["sensor"], _WATCHED_SENSOR_CLASSES),
            *snapshot.relevant(["cover"], _WATCHED_COVER_CLASSES),
            *snapshot.relevant(["lock"]),
        )
        if entity.platform not in RECHARGEABLE_PLATFORMS
        and not is_excluded(entity, "availability")
    ]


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
        """Report low replaceable batteries, at most one finding per device."""
        findings: list[Finding] = []
        lowest: dict[str, tuple[float, EntitySnapshot]] = {}
        batteries = battery_sensors(snapshot)
        for entity in batteries:
            if entity.domain != "sensor" or (level := entity.numeric) is None:
                continue
            key = f"{self.id}:{entity.entity_id}"
            limit = self.threshold + (self.hysteresis if key in open_keys else 0.0)
            if level >= limit:
                continue
            group = entity.device_id or entity.entity_id
            if group not in lowest or level < lowest[group][0]:
                lowest[group] = (level, entity)
        for level, entity in lowest.values():
            findings.append(
                entity_finding(
                    self.id,
                    entity,
                    category=Category.DEVICE_HEALTH,
                    reason=f"{entity.owner_name}: battery at {level:.0f} %",
                    reason_data={"level": round(level)},
                    urgency=0.1 + 0.2 * max(0.0, 1.0 - level / self.threshold),
                    importance=0.4,
                    detected_at=snapshot.now,
                    name=entity.owner_name,
                )
            )
        reported_devices = {
            entity.device_id for _, entity in lowest.values() if entity.device_id
        }
        for entity in batteries:
            if entity.domain != "binary_sensor" or entity.state != "on":
                continue
            if entity.device_id and entity.device_id in reported_devices:
                continue
            findings.append(
                entity_finding(
                    self.id,
                    entity,
                    category=Category.DEVICE_HEALTH,
                    reason=f"{entity.owner_name} reports a low battery",
                    reason_data={},
                    urgency=0.2,
                    importance=0.4,
                    detected_at=snapshot.now,
                    name=entity.owner_name,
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
        findings: list[Finding] = []
        for entity in availability_watched(snapshot):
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
                    reason=f"{entity.owner_name} has been unavailable for {hours} h",
                    reason_data={"hours": hours},
                    urgency=0.5 if critical_role else 0.3,
                    importance=0.9 if critical_role else 0.4,
                    detected_at=snapshot.now,
                    name=entity.owner_name,
                )
            )
        return findings


# Radio sensors that measure something always in motion. When one of them
# sends nothing for hours yet stays "available", it is usually stuck.
_STALE_CLASSES: Final = frozenset({"temperature", "humidity"})


@dataclass
class StaleDetector:
    """Reports battery sensors that stay available but stop sending values.

    Many radio sensors keep their last value when they lose the connection,
    so Home Assistant never shows them as unavailable. Only temperature and
    humidity sensors on battery devices are watched: they report regularly,
    even when the value does not change.
    """

    id: str = "stale"
    after: timedelta = timedelta(hours=12)

    def evaluate(
        self, snapshot: HouseSnapshot, open_keys: frozenset[str]
    ) -> list[Finding]:
        """Return a finding for every stuck sensor."""
        findings: list[Finding] = []
        for entity in snapshot.relevant(["sensor"], _STALE_CLASSES):
            if is_excluded(entity, "availability"):
                continue
            if entity.state_class != "measurement" or not entity.available:
                continue
            silent = entity.silent_for(snapshot.now)
            if silent < self.after:
                continue
            if not any(
                other.device_class == "battery"
                for other in snapshot.device_entities(entity.device_id)
            ):
                continue
            hours = int(silent.total_seconds() // 3600)
            findings.append(
                entity_finding(
                    self.id,
                    entity,
                    category=Category.DEVICE_HEALTH,
                    reason=f"{entity.owner_name} has sent no new value for {hours} h",
                    reason_data={"hours": hours},
                    urgency=0.2,
                    importance=0.4,
                    detected_at=snapshot.now,
                    name=entity.owner_name,
                )
            )
        return findings
