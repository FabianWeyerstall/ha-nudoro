"""Compare the last week with earlier years and with the weather.

Two checks for meters (energy, gas, water), both on daily values from
long-term statistics:

- Season: the last seven days against the same time of year in up to four
  earlier years (five windows a year, a week apart), so heating in January
  is compared with other Januaries and the pool in July with other Julys.
- Weather: for meters whose daily use follows the outdoor temperature, a
  linear model of use against heating degrees, fitted on the last year. The
  last seven days are compared with what the model expects for the weather
  they actually had. Nudoro finds out by itself which meters follow the
  weather: the correlation must be strong.

When the weather model applies, it replaces the seasonal check: it knows
whether a cold week explains a high bill.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from statistics import median
from typing import Final

from .baseline import Aggregation, Deviation, material

WEEK: Final = 7
# A week counts with at most one missing day.
MIN_DAYS_PER_WEEK: Final = 6
SEASON_YEARS: Final = 4
SEASON_OFFSETS: Final = (-14, -7, 0, 7, 14)
MIN_SEASON_SAMPLES: Final = 5
# Heating degrees: how far the daily mean stays below this temperature.
HEATING_BASE: Final = 15.0
MODEL_DAYS: Final = 365
MIN_MODEL_DAYS: Final = 120
MIN_CORRELATION: Final = 0.7
# Weekly differences smaller than this share are never worth a word.
MIN_SHARE: Final = 0.2
_MAD_SCALE: Final = 1.4826
_DAILY_MATERIAL_FACTOR: Final = 4.0


def _week_floor(unit: str | None) -> float:
    return material(unit) * _DAILY_MATERIAL_FACTOR * WEEK


def week_total(
    days: Mapping[date, float],
    last_day: date,
    aggregation: Aggregation = Aggregation.CHANGE,
) -> float | None:
    """Return the total (meters) or mean of the seven days up to ``last_day``.

    One missing day is filled with the average of the others.
    """
    values = [
        days[day]
        for offset in range(WEEK)
        if (day := last_day - timedelta(days=offset)) in days
    ]
    if len(values) < MIN_DAYS_PER_WEEK:
        return None
    average = sum(values) / len(values)
    return average * WEEK if aggregation is Aggregation.CHANGE else average


def _years_back(day: date, years: int) -> date:
    try:
        return day.replace(year=day.year - years)
    except ValueError:  # 29 February
        return day.replace(year=day.year - years, day=28)


def season_samples(
    days: Mapping[date, float], last_day: date, aggregation: Aggregation
) -> list[float]:
    """Return weekly values from the same time of year in earlier years."""
    samples: list[float] = []
    for years in range(1, SEASON_YEARS + 1):
        anchor = _years_back(last_day, years)
        for offset in SEASON_OFFSETS:
            value = week_total(days, anchor + timedelta(days=offset), aggregation)
            if value is not None:
                samples.append(value)
    return samples


def _robust_sigma(values: Sequence[float], mid: float, floor: float) -> float:
    mad = median(abs(value - mid) for value in values)
    return max(_MAD_SCALE * mad, 0.1 * abs(mid), floor, 1e-9)


def seasonal_deviation(
    days: Mapping[date, float],
    today: date,
    unit: str | None,
    *,
    threshold: float,
    aggregation: Aggregation = Aggregation.CHANGE,
) -> Deviation | None:
    """Return a deviation if the last week is far off this time of year."""
    last_day = today - timedelta(days=1)
    value = week_total(days, last_day, aggregation)
    samples = season_samples(days, last_day, aggregation)
    if value is None or len(samples) < MIN_SEASON_SAMPLES:
        return None
    mid = median(samples)
    sigma = _robust_sigma(samples, mid, _week_floor(unit) / 2)
    z = (value - mid) / sigma
    if abs(z) < threshold:
        return None
    if abs(value - mid) < max(MIN_SHARE * abs(mid), _week_floor(unit)):
        return None
    return Deviation(
        direction=1 if z > 0 else -1,
        z=abs(z),
        value=value,
        expected=mid,
        kind="season",
    )


@dataclass(frozen=True)
class WeatherModel:
    """Daily use = intercept + slope * heating degrees."""

    intercept: float
    slope: float
    correlation: float
    # Robust spread of weekly residuals (actual minus expected).
    week_sigma: float
    days: int

    def expected(self, temperature: float) -> float:
        """Return the expected daily use at this daily mean temperature."""
        return self.intercept + self.slope * max(0.0, HEATING_BASE - temperature)


def fit_weather_model(
    days: Mapping[date, float],
    temperatures: Mapping[date, float],
    today: date,
    unit: str | None,
) -> WeatherModel | None:
    """Fit use against heating degrees on the year before the last week.

    Returns None unless the meter clearly follows the cold: enough days, a
    positive slope and a correlation of at least 0.7.
    """
    end = today - timedelta(days=WEEK + 1)
    pairs = [
        (max(0.0, HEATING_BASE - temperatures[day]), days[day])
        for offset in range(MODEL_DAYS)
        if (day := end - timedelta(days=offset)) in days and day in temperatures
    ]
    if len(pairs) < MIN_MODEL_DAYS:
        return None
    count = len(pairs)
    mean_x = sum(x for x, _ in pairs) / count
    mean_y = sum(y for _, y in pairs) / count
    sxx = sum((x - mean_x) ** 2 for x, _ in pairs)
    syy = sum((y - mean_y) ** 2 for _, y in pairs)
    sxy = sum((x - mean_x) * (y - mean_y) for x, y in pairs)
    if sxx <= 0 or syy <= 0:
        return None
    slope = sxy / sxx
    correlation = sxy / (sxx * syy) ** 0.5
    if slope <= 0 or correlation < MIN_CORRELATION:
        return None
    intercept = mean_y - slope * mean_x
    model = WeatherModel(intercept, slope, correlation, 1.0, count)
    weekly: list[float] = []
    for block in range(MODEL_DAYS // WEEK):
        block_end = end - timedelta(days=block * WEEK)
        week_days = [block_end - timedelta(days=offset) for offset in range(WEEK)]
        if all(day in days and day in temperatures for day in week_days):
            weekly.append(
                sum(days[day] - model.expected(temperatures[day]) for day in week_days)
            )
    if len(weekly) < MIN_SEASON_SAMPLES:
        return None
    sigma = _robust_sigma(weekly, median(weekly), _week_floor(unit) / 2)
    return WeatherModel(intercept, slope, correlation, sigma, count)


def weather_deviation(
    days: Mapping[date, float],
    temperatures: Mapping[date, float],
    today: date,
    unit: str | None,
    model: WeatherModel,
    *,
    threshold: float,
) -> Deviation | None:
    """Return a deviation if the last week used far more or less than expected."""
    last_day = today - timedelta(days=1)
    week_days = [last_day - timedelta(days=offset) for offset in range(WEEK)]
    known = [day for day in week_days if day in days and day in temperatures]
    if len(known) < MIN_DAYS_PER_WEEK:
        return None
    scale = WEEK / len(known)
    value = sum(days[day] for day in known) * scale
    expected = sum(model.expected(temperatures[day]) for day in known) * scale
    z = (value - expected) / max(model.week_sigma, 0.1 * abs(expected), 1e-9)
    if abs(z) < threshold:
        return None
    if abs(value - expected) < max(MIN_SHARE * abs(expected), _week_floor(unit)):
        return None
    return Deviation(
        direction=1 if z > 0 else -1,
        z=abs(z),
        value=value,
        expected=expected,
        kind="weather",
    )
