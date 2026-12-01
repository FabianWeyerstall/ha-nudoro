"""What Nudoro watches on its own, without labels or setup.

Every check works on a group of devices: safety detectors, windows and doors,
batteries and so on. Nudoro sorts devices into these groups by itself; in the
panel people can open a group, see every device with its room, take one out
or add one Nudoro did not recognise. The detectors use the very same
membership, so what the panel shows is exactly what is watched.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Final

from .baseline import BASELINE_LABEL, CLIMATE_DEVICE_CLASSES, baseline_aggregation
from .detectors.device_health import availability_watched, battery_sensors
from .detectors.heating import thermostats
from .detectors.household import (
    APPLIANCE_LABEL,
    COOLING_LABEL,
    DAILY_RUN_LABEL,
    is_appliance,
    is_cooling,
)
from .detectors.openings import OPENING_LABEL, opening_kind
from .detectors.security import (
    ALARM_LABEL,
    MOTION_LABEL,
    is_alarm_sensor,
    is_motion_sensor,
)
from .snapshot import EntitySnapshot, HouseSnapshot, is_excluded

# The groups in the order the panel shows them.
GROUPS: Final = (
    "alarms",
    "motion",
    "openings",
    "batteries",
    "availability",
    "consumption",
    "climate",
    "thermostats",
    "appliances",
    "cooling",
    "daily_runs",
)

# Groups that take devices Nudoro did not recognise, and the label that
# puts a device into the group.
INCLUDE_LABELS: Final = {
    "alarms": ALARM_LABEL,
    "motion": MOTION_LABEL,
    "openings": OPENING_LABEL,
    "consumption": BASELINE_LABEL,
    "climate": BASELINE_LABEL,
    "appliances": APPLIANCE_LABEL,
    "cooling": COOLING_LABEL,
    "daily_runs": DAILY_RUN_LABEL,
}

_PUMP_WORDS: Final = (
    "pump",
    "zirkulation",
    "circulation",
    "filter",
    "umwaelz",
    "umwälz",
)


def _detail(group: str, entity: EntitySnapshot) -> str | None:
    """Return the kind of member, such as "moisture" or "window"."""
    if group == "openings":
        return opening_kind(entity)
    if group in ("alarms", "consumption", "climate"):
        return entity.device_class or ("safety" if group == "alarms" else None)
    return None


def _baseline_group(entity: EntitySnapshot, snapshot: HouseSnapshot) -> str | None:
    if baseline_aggregation(entity, snapshot) is None:
        return None
    return "climate" if entity.device_class in CLIMATE_DEVICE_CLASSES else "consumption"


def members(
    snapshot: HouseSnapshot, group: str
) -> list[tuple[EntitySnapshot, str | None]]:
    """Return the devices in a group, each with its kind."""
    if group == "batteries":
        found = battery_sensors(snapshot)
    elif group == "availability":
        found = availability_watched(snapshot)
    elif group == "thermostats":
        found = [
            entity
            for entity in snapshot.entities
            if entity.domain == "climate" and not is_excluded(entity, "thermostats")
        ]
    else:
        found = [e for e in snapshot.entities if is_member(snapshot, group, e)]
    return [(entity, _detail(group, entity)) for entity in found]


def is_member(snapshot: HouseSnapshot, group: str, entity: EntitySnapshot) -> bool:
    """Return whether one entity belongs to a group."""
    checks: dict[str, Callable[[], bool]] = {
        "alarms": lambda: is_alarm_sensor(entity),
        "motion": lambda: is_motion_sensor(entity),
        "openings": lambda: opening_kind(entity) is not None,
        "batteries": lambda: entity in battery_sensors(snapshot),
        "availability": lambda: entity in availability_watched(snapshot),
        "consumption": lambda: _baseline_group(entity, snapshot) == "consumption",
        "climate": lambda: _baseline_group(entity, snapshot) == "climate",
        "thermostats": lambda: (
            entity.domain == "climate" and not is_excluded(entity, "thermostats")
        ),
        "appliances": lambda: is_appliance(entity),
        "cooling": lambda: is_cooling(entity),
        "daily_runs": lambda: (
            DAILY_RUN_LABEL in entity.labels and not is_excluded(entity, "daily_runs")
        ),
    }
    return checks[group]()


def candidates(
    snapshot: HouseSnapshot, group: str
) -> list[tuple[EntitySnapshot, bool]] | None:
    """Return what could be added to a group, each with whether it is suggested.

    None means the group cannot take devices by hand.
    """
    if group not in INCLUDE_LABELS:
        return None

    def fits(entity: EntitySnapshot) -> bool:
        domain, device_class = entity.domain, entity.device_class
        if group in ("alarms", "motion"):
            return domain == "binary_sensor"
        if group == "openings":
            return domain in ("binary_sensor", "cover")
        if group in ("consumption", "climate"):
            return (
                domain == "sensor"
                and entity.state_class is not None
                and (device_class in CLIMATE_DEVICE_CLASSES) == (group == "climate")
            )
        if group in ("appliances", "cooling"):
            return domain == "sensor" and device_class == "power"
        # Daily runs: switches, fans and power sensors.
        return domain in ("switch", "input_boolean", "fan") or (
            domain == "sensor" and device_class == "power"
        )

    result: list[tuple[EntitySnapshot, bool]] = []
    for entity in snapshot.entities:
        if not fits(entity) or is_excluded(entity, group):
            continue
        if is_member(snapshot, group, entity):
            continue
        suggested = group == "daily_runs" and any(
            word in entity.entity_id for word in _PUMP_WORDS
        )
        result.append((entity, suggested))
    return result


def coverage(snapshot: HouseSnapshot) -> dict[str, Any]:
    """Count what each group covers in this home."""
    result: dict[str, Any] = {group: len(members(snapshot, group)) for group in GROUPS}
    found = thermostats(snapshot)
    result["thermostats_with_area"] = sum(1 for entity in found if entity.area)
    return result
