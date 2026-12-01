"""Tests for the seasonal and weather-adjusted weekly checks."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
import math
from zoneinfo import ZoneInfo

import pytest

from custom_components.nudoro.core.baseline import (
    OUTDOOR_LABEL,
    Aggregation,
    BaselineReading,
    Profile,
    is_outdoor_thermometer,
)
from custom_components.nudoro.core.detectors.baseline import BaselineDetector
from custom_components.nudoro.core.seasonal import (
    fit_weather_model,
    seasonal_deviation,
    weather_deviation,
    week_total,
)
from custom_components.nudoro.core.snapshot import EntitySnapshot, HouseSnapshot

TODAY = date(2026, 12, 2)
BERLIN = ZoneInfo("Europe/Berlin")
NOISE = [0.0, 0.04, -0.03, 0.05, -0.02, 0.01, -0.04, 0.02, 0.03, -0.01, 0.0]


def temperature(day: date) -> float:
    """A smooth year: 1 °C in mid January, 19 °C in mid July."""
    return 10 - 9 * math.cos(2 * math.pi * (day.timetuple().tm_yday - 15) / 365)


def heat_pump(days: int, *, last_week_factor: float = 1.0) -> dict[date, float]:
    """Daily kWh of a heat pump that follows the cold, a little noisy."""
    values: dict[date, float] = {}
    for offset in range(1, days + 1):
        day = TODAY - timedelta(days=offset)
        use = 3 + 1.5 * max(0.0, 15 - temperature(day))
        use *= 1 + NOISE[offset % len(NOISE)]
        if offset <= 7:
            use *= last_week_factor
        values[day] = use
    return values


def temperatures(days: int) -> dict[date, float]:
    """The outdoor temperature on each day."""
    return {
        TODAY - timedelta(days=offset): temperature(TODAY - timedelta(days=offset))
        for offset in range(1, days + 1)
    }


class TestWeek:
    def test_week_total_fills_one_gap(self) -> None:
        days = {TODAY - timedelta(days=i): 2.0 for i in range(1, 7)}
        assert week_total(days, TODAY - timedelta(days=1)) == pytest.approx(14.0)
        days.pop(TODAY - timedelta(days=2))
        assert week_total(days, TODAY - timedelta(days=1)) is None


class TestSeason:
    def test_normal_week(self) -> None:
        assert (
            seasonal_deviation(heat_pump(3 * 365), TODAY, "kWh", threshold=3.5) is None
        )

    def test_much_more_than_other_years(self) -> None:
        days = heat_pump(3 * 365, last_week_factor=1.6)
        deviation = seasonal_deviation(days, TODAY, "kWh", threshold=3.5)
        assert deviation is not None
        assert deviation.kind == "season"
        assert deviation.direction == 1

    def test_needs_earlier_years(self) -> None:
        days = heat_pump(200, last_week_factor=3)
        assert seasonal_deviation(days, TODAY, "kWh", threshold=3.5) is None


class TestWeather:
    def test_model_finds_the_heating(self) -> None:
        model = fit_weather_model(heat_pump(500), temperatures(500), TODAY, "kWh")
        assert model is not None
        assert model.correlation > 0.95
        assert model.slope == pytest.approx(1.5, rel=0.1)

    def test_no_model_for_a_fridge(self) -> None:
        fridge = {
            day: 1.2 * (1 + NOISE[i % 11]) for i, day in enumerate(temperatures(500))
        }
        assert fit_weather_model(fridge, temperatures(500), TODAY, "kWh") is None

    def test_cold_week_is_not_an_anomaly(self) -> None:
        temps = temperatures(3 * 365)
        days = heat_pump(3 * 365)
        # A cold snap: ten degrees colder, and the heat pump uses accordingly.
        for offset in range(1, 8):
            day = TODAY - timedelta(days=offset)
            temps[day] -= 10
            days[day] = 3 + 1.5 * max(0.0, 15 - temps[day])
        model = fit_weather_model(days, temps, TODAY, "kWh")
        assert model is not None
        assert (
            weather_deviation(days, temps, TODAY, "kWh", model, threshold=3.5) is None
        )
        # Without the weather, the same week looks unusual.
        assert seasonal_deviation(days, TODAY, "kWh", threshold=3.5) is not None

    def test_more_than_the_weather_explains(self) -> None:
        temps = temperatures(500)
        days = heat_pump(500, last_week_factor=1.5)
        model = fit_weather_model(days, temps, TODAY, "kWh")
        deviation = weather_deviation(days, temps, TODAY, "kWh", model, threshold=3.5)
        assert deviation is not None
        assert deviation.kind == "weather"
        assert deviation.direction == 1


class TestDetector:
    def test_weather_finding(self) -> None:
        temps = temperatures(500)
        days = heat_pump(500, last_week_factor=1.5)
        reading = BaselineReading(
            entity_id="sensor.heat_pump_energy",
            aggregation=Aggregation.CHANGE,
            unit="kWh",
            profile=Profile(),
            days=days,
            weather_model=fit_weather_model(days, temps, TODAY, "kWh"),
        )
        entity = EntitySnapshot(
            "sensor.heat_pump_energy",
            "1",
            datetime(2026, 12, 2, 12, tzinfo=UTC),
            name="Wärmepumpe",
            device_class="energy",
        )
        snapshot = HouseSnapshot(
            now=datetime(2026, 12, 2, 12, tzinfo=UTC),
            entities=(entity,),
            baselines={reading.entity_id: reading},
            timezone=BERLIN,
            outdoor_days=temps,
        )
        [finding] = BaselineDetector().evaluate(snapshot, frozenset())
        assert finding.key == "baseline_week:sensor.heat_pump_energy"
        assert finding.reason_key == "baseline_weather_high"
        assert finding.reason.startswith("Wärmepumpe: last 7 days more than usual")


class TestOutdoorThermometer:
    @pytest.mark.parametrize(
        ("entity_id", "name", "expected"),
        [
            ("sensor.aussentemperatur", "Außentemperatur", True),
            ("sensor.wetterstation_temperature", "Wetterstation Temperatur", True),
            ("sensor.outdoor_temperature", "", True),
            ("sensor.wetterstation_taupunkt", "Taupunkt", False),
            ("sensor.aussen_temperatur_min", "", False),
            ("sensor.pool_temperatur", "Pool", False),
            ("sensor.wohnzimmer_temperatur", "Wohnzimmer", False),
        ],
    )
    def test_by_name(self, entity_id: str, name: str, expected: bool) -> None:
        sensor = EntitySnapshot(
            entity_id,
            "5",
            datetime(2026, 12, 2, tzinfo=UTC),
            name=name,
            device_class="temperature",
            state_class="measurement",
        )
        assert is_outdoor_thermometer(sensor) is expected

    def test_label(self) -> None:
        sensor = EntitySnapshot(
            "sensor.t1",
            "5",
            datetime(2026, 12, 2, tzinfo=UTC),
            device_class="temperature",
            state_class="measurement",
            labels=frozenset({OUTDOOR_LABEL}),
        )
        assert is_outdoor_thermometer(sensor)
