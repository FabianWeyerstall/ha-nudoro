"""Tests for the overview of what Nudoro watches on its own."""

from __future__ import annotations

from custom_components.nudoro.core.coverage import coverage
from custom_components.nudoro.core.detectors.household import DAILY_RUN_LABEL
from custom_components.nudoro.core.snapshot import EntitySnapshot

from .helpers import NOW, entity, snapshot


def test_counts() -> None:
    home = snapshot(
        entity("binary_sensor.window", "off", device_class="window"),
        entity("cover.garage", "closed", device_class="garage"),
        entity("sensor.remote_battery", "80", device_class="battery"),
        entity("sensor.waschmaschine_power", "0", device_class="power"),
        EntitySnapshot(
            "sensor.house_power",
            "500",
            NOW,
            device_class="power",
            state_class="measurement",
        ),
        EntitySnapshot(
            "sensor.bad_temperature",
            "21",
            NOW,
            device_class="temperature",
            state_class="measurement",
            device_id="bad",
        ),
        EntitySnapshot(
            "sensor.bad_humidity",
            "55",
            NOW,
            device_class="humidity",
            state_class="measurement",
            device_id="bad",
        ),
        EntitySnapshot(
            "sensor.drucker_bett",
            "60",
            NOW,
            device_class="temperature",
            state_class="measurement",
        ),
        EntitySnapshot("climate.bad", "heat", NOW, area="Bad"),
        EntitySnapshot("climate.flur", "heat", NOW),
        entity("switch.pool_pump", "off", labels=frozenset({DAILY_RUN_LABEL})),
    )
    result = coverage(home)
    assert result == {
        "alarms": 0,
        "motion": 0,
        "openings": 2,
        "batteries": 1,
        "availability": 5,
        "consumption": 1,
        "climate": 2,
        "thermostats": 2,
        "thermostats_with_area": 1,
        "appliances": 1,
        "cooling": 0,
        "daily_runs": 1,
    }
