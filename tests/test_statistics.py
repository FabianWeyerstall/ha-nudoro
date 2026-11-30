"""The baseline source reads real long-term statistics from the recorder."""

from __future__ import annotations

from datetime import datetime, timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.recorder import Recorder
from homeassistant.components.recorder.models import StatisticMeanType
from homeassistant.components.recorder.statistics import async_import_statistics
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)

from custom_components.nudoro.adapters.signals import build_snapshot
from custom_components.nudoro.adapters.statistics import BaselineSource
from custom_components.nudoro.core.baseline import Aggregation
from custom_components.nudoro.core.detectors.baseline import BaselineDetector


@pytest.fixture(autouse=True)
def mock_recorder_before_hass(async_test_recorder: object) -> None:
    """Prepare the recorder before Home Assistant starts."""


FREEZER = "sensor.freezer_power"
METER = "sensor.house_energy"
PV = "sensor.pv_power"
NOW = "2026-12-02 20:30:00+00:00"  # 12:30 in US/Pacific


def _hours(end: datetime, count: int) -> list[datetime]:
    return [end - timedelta(hours=count - index) for index in range(count)]


async def test_profiles_and_recent_hours(
    recorder_mock: Recorder, hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """Profiles come from eight weeks of history; a hot freezer is found."""
    freezer.move_to(NOW)
    now = dt_util.utcnow()
    hour = now.replace(minute=0, second=0, microsecond=0)
    for entity_id, attributes in (
        (
            FREEZER,
            {
                "device_class": "power",
                "state_class": "measurement",
                "unit_of_measurement": "W",
                "friendly_name": "Freezer",
            },
        ),
        (
            METER,
            {
                "device_class": "energy",
                "state_class": "total_increasing",
                "unit_of_measurement": "kWh",
            },
        ),
        (
            PV,
            {
                "device_class": "power",
                "state_class": "measurement",
                "unit_of_measurement": "W",
            },
        ),
    ):
        hass.states.async_set(entity_id, "100", attributes)

    history = _hours(hour, 30 * 24)
    # The last three hours the freezer ran hot.
    freezer_stats = [
        {
            "start": start,
            "mean": 300.0 if start >= hour - timedelta(hours=3) else 100.0,
            "min": 90.0,
            "max": 110.0,
        }
        for start in history
    ]
    async_import_statistics(
        hass,
        {
            "mean_type": StatisticMeanType.ARITHMETIC,
            "has_sum": False,
            "name": "Freezer",
            "source": "recorder",
            "statistic_id": FREEZER,
            "unit_class": "power",
            "unit_of_measurement": "W",
        },
        freezer_stats,
    )
    total = 0.0
    meter_stats = []
    for start in history:
        total += 0.5
        meter_stats.append({"start": start, "sum": total, "state": total})
    async_import_statistics(
        hass,
        {
            "mean_type": StatisticMeanType.NONE,
            "has_sum": True,
            "name": "House energy",
            "source": "recorder",
            "statistic_id": METER,
            "unit_class": "energy",
            "unit_of_measurement": "kWh",
        },
        meter_stats,
    )
    await async_wait_recording_done(hass)

    source = BaselineSource(hass)
    assert source.available
    await source.async_refresh_profiles(build_snapshot(hass, now, None), now)

    status = source.status()
    # The PV sensor is left out, the other two are watched and ready.
    assert status["watched"] == 2
    assert status["ready"] == 2
    readings = source.readings
    assert set(readings) == {FREEZER, METER}
    assert readings[METER].aggregation is Aggregation.CHANGE
    assert readings[METER].unit == "kWh"
    assert readings[FREEZER].recent[-1].value == 300.0
    meter_slot = next(iter(readings[METER].profile.hourly.values()))
    assert meter_slot.median == 0.5

    snapshot = build_snapshot(hass, now, None, readings)
    findings = BaselineDetector().evaluate(snapshot, frozenset())
    assert [f.key for f in findings] == [f"baseline:{FREEZER}"]
    assert findings[0].reason_data["entity"] == "Freezer"


async def test_without_recorder(hass: HomeAssistant) -> None:
    """No recorder, no baselines, no errors."""
    source = BaselineSource(hass)
    assert not source.available
    now = dt_util.utcnow()
    await source.async_refresh_profiles(build_snapshot(hass, now, None), now)
    await source.async_refresh_recent(now)
    assert source.readings == {}
    assert source.status()["watched"] == 0
