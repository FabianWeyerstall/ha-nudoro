"""What Nudoro watches on its own, without labels or setup.

The panel shows this so people can see that nothing needs configuring, and
spot what Nudoro did not find (an outdoor thermometer, thermostats in areas).
"""

from __future__ import annotations

from typing import Any

from .baseline import CLIMATE_DEVICE_CLASSES, baseline_aggregation
from .detectors.device_health import (
    _WATCHED_BINARY_SENSOR_CLASSES,
    _WATCHED_COVER_CLASSES,
    _WATCHED_SENSOR_CLASSES,
)
from .detectors.household import DAILY_RUN_LABEL, is_appliance, is_cooling
from .detectors.openings import _BINARY_SENSOR_KINDS, _COVER_KINDS
from .detectors.security import ALARM_DEVICE_CLASSES
from .snapshot import HouseSnapshot


def coverage(snapshot: HouseSnapshot) -> dict[str, Any]:
    """Count what each kind of check covers in this home."""
    openings = len(snapshot.relevant(["binary_sensor"], _BINARY_SENSOR_KINDS)) + len(
        snapshot.relevant(["cover"], _COVER_KINDS)
    )
    batteries = len(snapshot.relevant(["sensor", "binary_sensor"], ["battery"]))
    availability = sum(
        len(group)
        for group in (
            snapshot.relevant(["binary_sensor"], _WATCHED_BINARY_SENSOR_CLASSES),
            snapshot.relevant(["sensor"], _WATCHED_SENSOR_CLASSES),
            snapshot.relevant(["cover"], _WATCHED_COVER_CLASSES),
            snapshot.relevant(["lock"]),
        )
    )
    consumption = climate = 0
    for entity in snapshot.entities:
        if baseline_aggregation(entity, snapshot) is None:
            continue
        if entity.device_class in CLIMATE_DEVICE_CLASSES:
            climate += 1
        else:
            consumption += 1
    thermostats = [e for e in snapshot.entities if e.domain == "climate"]
    return {
        "alarms": len(snapshot.relevant(["binary_sensor"], ALARM_DEVICE_CLASSES)),
        "motion": len(
            snapshot.relevant(["binary_sensor"], ["motion", "occupancy", "presence"])
        ),
        "openings": openings,
        "batteries": batteries,
        "availability": availability,
        "consumption": consumption,
        "climate": climate,
        "thermostats": len(thermostats),
        "thermostats_with_area": sum(1 for e in thermostats if e.area),
        "appliances": sum(1 for e in snapshot.entities if is_appliance(e)),
        "cooling": sum(1 for e in snapshot.entities if is_cooling(e)),
        "daily_runs": sum(1 for e in snapshot.entities if DAILY_RUN_LABEL in e.labels),
    }
