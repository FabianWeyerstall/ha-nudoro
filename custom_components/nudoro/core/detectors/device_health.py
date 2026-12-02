"""Detectors for the state of devices: batteries and availability."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
import re
from typing import Final

from ..models import Category, Finding
from ..snapshot import EntitySnapshot, HouseSnapshot, is_excluded
from .base import by_device, device_finding, entity_finding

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


# Helpers and calculations: when they are unavailable, no radio is to blame.
_VIRTUAL_PLATFORMS: Final = frozenset(
    {
        "template",
        "group",
        "utility_meter",
        "statistics",
        "derivative",
        "integration",
        "min_max",
        "filter",
        "threshold",
        "trend",
        "history_stats",
        "command_line",
        "rest",
        "scrape",
        "sql",
        "sun",
        "time_date",
        "workday",
        "nudoro",
    }
)

# Names people know the integrations by.
PLATFORM_NAMES: Final = {
    "zha": "Zigbee (ZHA)",
    "mqtt": "MQTT",
    "deconz": "deCONZ",
    "zwave_js": "Z-Wave",
    "matter": "Matter",
    "homematic": "Homematic",
    "homematicip_cloud": "Homematic IP",
    "hue": "Philips Hue",
    "tradfri": "IKEA Trådfri",
    "shelly": "Shelly",
    "esphome": "ESPHome",
    "tuya": "Tuya",
    "knx": "KNX",
    "fritzbox": "FRITZ!SmartHome",
    "netatmo": "Netatmo",
    "tado": "tado°",
    "bthome": "BTHome",
    "xiaomi_ble": "Xiaomi BLE",
    "switchbot": "SwitchBot",
}


@dataclass(frozen=True)
class Outage:
    """Many devices of one integration went offline together."""

    platform: str
    devices: tuple[EntitySnapshot, ...]
    total: int
    since: datetime


def find_outages(
    snapshot: HouseSnapshot,
    *,
    together: timedelta = timedelta(minutes=10),
    settle: timedelta = timedelta(minutes=15),
    min_devices: int = 3,
    many: int = 5,
    share: float = 0.5,
) -> dict[str, Outage]:
    """Return integrations where many devices went unavailable at once.

    That points at one cause: a Zigbee coordinator, a bridge, the MQTT broker,
    a cloud or the network. A device counts when all its entities are
    unavailable; the devices must have dropped out within ``together`` of
    each other and stayed out for ``settle``, so a restart does not count.
    """
    devices: dict[str, dict[str, list[EntitySnapshot]]] = {}
    for entity in snapshot.entities:
        platform = entity.platform
        if (
            platform is None
            or platform in _VIRTUAL_PLATFORMS
            or platform in RECHARGEABLE_PLATFORMS
            or is_excluded(entity, "availability")
        ):
            continue
        key = entity.device_id or entity.entity_id
        devices.setdefault(platform, {}).setdefault(key, []).append(entity)
    outages: dict[str, Outage] = {}
    for platform, found in devices.items():
        if len(found) < min_devices:
            continue
        down = sorted(
            (
                min(entities, key=lambda e: e.last_changed)
                for entities in found.values()
                if all(e.state == "unavailable" for e in entities)
            ),
            key=lambda e: e.last_changed,
        )
        down = [e for e in down if e.unchanged_for(snapshot.now) >= settle]
        best: list[EntitySnapshot] = []
        start = 0
        for end, entity in enumerate(down):
            while entity.last_changed - down[start].last_changed > together:
                start += 1
            if end - start + 1 > len(best):
                best = down[start : end + 1]
        if len(best) >= min_devices and (
            len(best) >= many or len(best) / len(found) >= share
        ):
            outages[platform] = Outage(
                platform=platform,
                devices=tuple(best),
                total=len(found),
                since=best[0].last_changed,
            )
    return outages


@dataclass(frozen=True)
class UnavailableDetector:
    """A watched device has stopped reporting for a long time.

    When many devices of one integration drop out together, one finding
    names the likely cause instead of one finding per device.
    """

    id: str = "unavailable"
    threshold: timedelta = timedelta(hours=6)

    def evaluate(
        self, snapshot: HouseSnapshot, open_keys: frozenset[str]
    ) -> list[Finding]:
        """Report outages, and watched entities unavailable past the threshold."""
        findings: list[Finding] = []
        outages = find_outages(snapshot)
        for outage in outages.values():
            findings.append(_outage_finding(self.id, outage, snapshot.now))
        down = [
            entity
            for entity in availability_watched(snapshot)
            if not entity.available
            and entity.platform not in outages
            and entity.unchanged_for(snapshot.now) >= self.threshold
        ]
        for entities in by_device(down).values():
            hours = int(
                max(e.unchanged_for(snapshot.now) for e in entities).total_seconds()
                // 3600
            )
            critical_role = any(
                e.domain == "lock" or e.device_class in SAFETY_DEVICE_CLASSES
                for e in entities
            )
            findings.append(
                device_finding(
                    self.id,
                    entities,
                    category=Category.DEVICE_HEALTH,
                    reason=f"{entities[0].owner_name} unavailable for {hours} h",
                    reason_data={"hours": hours},
                    urgency=0.5 if critical_role else 0.3,
                    importance=0.9 if critical_role else 0.4,
                    detected_at=snapshot.now,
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
        stuck: list[EntitySnapshot] = []
        for entity in snapshot.relevant(["sensor"], _STALE_CLASSES):
            if is_excluded(entity, "availability"):
                continue
            if entity.state_class != "measurement" or not entity.available:
                continue
            if entity.silent_for(snapshot.now) < self.after:
                continue
            if not any(
                other.device_class == "battery"
                for other in snapshot.device_entities(entity.device_id)
            ):
                continue
            stuck.append(entity)
        for entities in by_device(stuck).values():
            silent = max(e.silent_for(snapshot.now) for e in entities)
            hours = int(silent.total_seconds() // 3600)
            findings.append(
                device_finding(
                    self.id,
                    entities,
                    category=Category.DEVICE_HEALTH,
                    reason=f"{entities[0].owner_name} sent nothing new for {hours} h",
                    reason_data={"hours": hours},
                    urgency=0.2,
                    importance=0.4,
                    detected_at=snapshot.now,
                )
            )
        return findings


def _outage_finding(detector_id: str, outage: Outage, now: datetime) -> Finding:
    """One finding for an integration whose devices dropped out together."""
    minutes = int((now - outage.since).total_seconds() // 60)
    source = PLATFORM_NAMES.get(outage.platform, outage.platform)
    critical_role = any(
        entity.domain == "lock" or entity.device_class in SAFETY_DEVICE_CLASSES
        for entity in outage.devices
    )
    areas = tuple(dict.fromkeys(e.area for e in outage.devices if e.area))
    return Finding(
        key=f"{detector_id}:integration:{outage.platform}",
        detector=detector_id,
        category=Category.DEVICE_HEALTH,
        reason=(
            f"{source}: {len(outage.devices)} of {outage.total} devices "
            f"unreachable together for {minutes} min"
        ),
        reason_key="unavailable_group",
        reason_data={
            "source": source,
            "count": len(outage.devices),
            "total": outage.total,
            "minutes": minutes,
        },
        urgency=0.6,
        importance=0.9 if critical_role else 0.8,
        areas=areas,
        entity_ids=tuple(e.entity_id for e in outage.devices[:10]),
        detected_at=now,
    )
