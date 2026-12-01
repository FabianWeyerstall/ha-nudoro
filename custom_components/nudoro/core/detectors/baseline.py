"""Detector for sensors that are clearly off their normal values."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from ..baseline import (
    CLIMATE_DEVICE_CLASSES,
    Aggregation,
    BaselineReading,
    Deviation,
    daily_deviation,
    hourly_deviation,
    night_deviation,
)
from ..models import Category, Finding
from ..seasonal import seasonal_deviation, weather_deviation
from ..snapshot import HouseSnapshot

DETECTOR_ID: Final = "baseline"
_CONSUMPTION_CLASSES: Final = frozenset({"power", "energy", "gas", "water"})
# Base load only makes sense for electricity.
_BASE_LOAD_CLASSES: Final = frozenset({"power", "energy"})


def _rounded(value: float) -> float:
    """Round to three significant digits, enough for a hint."""
    if value == 0:
        return 0.0
    magnitude = abs(value)
    digits = (
        0 if magnitude >= 100 else 1 if magnitude >= 10 else 2 if magnitude >= 1 else 3
    )
    return round(value, digits)


@dataclass
class BaselineDetector:
    """Reports sensors whose recent hours or last day are far from normal.

    An hourly finding needs ``hours`` hours in a row that are each at least
    ``threshold`` spreads off in the same direction. It stays open while they
    are at least ``threshold_close`` off. A daily finding compares yesterday
    with the usual weekday or weekend. At most ``max_findings`` sensors are
    reported at once, the strongest first, so a strange day does not flood
    anyone.
    """

    id: str = DETECTOR_ID
    hours: int = 3
    threshold: float = 4.0
    threshold_close: float = 3.0
    day_threshold: float = 3.5
    day_threshold_close: float = 2.5
    max_findings: int = 8

    def evaluate(
        self, snapshot: HouseSnapshot, open_keys: frozenset[str]
    ) -> list[Finding]:
        """Return findings for sensors that are off their normal values."""
        scored: list[tuple[float, Finding]] = []
        for reading in snapshot.baselines.values():
            hour_key = f"{self.id}:{reading.entity_id}"
            deviation = hourly_deviation(
                reading,
                snapshot.now,
                snapshot.timezone,
                hours=self.hours,
                threshold=self.threshold_close
                if hour_key in open_keys
                else self.threshold,
            )
            if deviation is not None:
                scored.append(
                    (deviation.z, self._finding(snapshot, reading, deviation, hour_key))
                )
            day_key = f"{self.id}_day:{reading.entity_id}"
            day = daily_deviation(
                reading,
                snapshot.now,
                snapshot.timezone,
                threshold=self.day_threshold_close
                if day_key in open_keys
                else self.day_threshold,
            )
            if day is not None:
                scored.append((day.z, self._finding(snapshot, reading, day, day_key)))
            entity = snapshot.get(reading.entity_id)
            week_key = f"{self.id}_week:{reading.entity_id}"
            week = self._week(
                snapshot,
                reading,
                self.day_threshold_close
                if week_key in open_keys
                else self.day_threshold,
            )
            if week is not None:
                scored.append(
                    (week.z, self._finding(snapshot, reading, week, week_key))
                )
            if entity is None or entity.device_class not in _BASE_LOAD_CLASSES:
                continue
            night_key = f"{self.id}_night:{reading.entity_id}"
            night = night_deviation(
                reading,
                snapshot.now,
                snapshot.timezone,
                threshold=self.day_threshold_close
                if night_key in open_keys
                else self.day_threshold,
            )
            if night is not None:
                scored.append(
                    (night.z, self._finding(snapshot, reading, night, night_key))
                )
        scored.sort(key=lambda item: item[0], reverse=True)
        kept = scored[: self.max_findings]
        # Findings that are already open stay open even if stronger ones
        # arrive, so the list does not flicker.
        kept_keys = {finding.key for _, finding in kept}
        kept += [
            item
            for item in scored[self.max_findings :]
            if item[1].key in open_keys and item[1].key not in kept_keys
        ]
        return [finding for _, finding in kept]

    @staticmethod
    def _week(
        snapshot: HouseSnapshot, reading: BaselineReading, threshold: float
    ) -> Deviation | None:
        if reading.aggregation is not Aggregation.CHANGE or not reading.days:
            return None
        today = snapshot.now.astimezone(snapshot.timezone).date()
        if reading.weather_model is not None and snapshot.outdoor_days:
            return weather_deviation(
                reading.days,
                snapshot.outdoor_days,
                today,
                reading.unit,
                reading.weather_model,
                threshold=threshold,
            )
        return seasonal_deviation(
            reading.days, today, reading.unit, threshold=threshold
        )

    def _finding(
        self,
        snapshot: HouseSnapshot,
        reading: BaselineReading,
        deviation: Deviation,
        key: str,
    ) -> Finding:
        entity = snapshot.get(reading.entity_id)
        name = entity.display_name if entity else reading.entity_id
        daily = deviation.kind != "hours"
        high = deviation.direction > 0
        unit = reading.unit or ""
        device_class = entity.device_class if entity else None
        if device_class in _CONSUMPTION_CLASSES:
            category = Category.ENERGY
        elif device_class in CLIMATE_DEVICE_CLASSES:
            category = Category.COMFORT
        else:
            category = Category.HOUSEHOLD
        start = self.day_threshold if daily else self.threshold
        strength = min(max(deviation.z - start, 0.0), 4.0) / 4.0
        if deviation.kind in ("season", "weather"):
            word = "more" if high else "less"
            context = (
                "for this weather"
                if deviation.kind == "weather"
                else "for this time of year"
            )
            reason = (
                f"{name}: last 7 days {word} than usual {context} "
                f"({_rounded(deviation.value)} {unit} instead of about "
                f"{_rounded(deviation.expected)} {unit})"
            )
            reason_key = f"baseline_{deviation.kind}_{'high' if high else 'low'}"
            urgency = 0.2 + 0.15 * strength
        elif deviation.kind == "night":
            reason = (
                f"{name}: base load last night higher than usual "
                f"({_rounded(deviation.value)} {unit} instead of about "
                f"{_rounded(deviation.expected)} {unit})"
            )
            reason_key = "baseline_night_high"
            urgency = 0.2 + 0.15 * strength
        elif daily:
            reason = (
                f"{name}: yesterday {'well above' if high else 'well below'} normal "
                f"({_rounded(deviation.value)} {unit} instead of about "
                f"{_rounded(deviation.expected)} {unit})"
            )
            reason_key = "baseline_day_high" if high else "baseline_day_low"
            urgency = 0.25 + 0.15 * strength
        else:
            reason = (
                f"{name}: {deviation.hours} h {'well above' if high else 'well below'} "
                f"normal ({_rounded(deviation.value)} {unit} instead of about "
                f"{_rounded(deviation.expected)} {unit})"
            )
            reason_key = "baseline_high" if high else "baseline_low"
            urgency = 0.3 + 0.3 * strength
        return Finding(
            key=key,
            detector=self.id,
            category=category,
            reason=reason.replace(" )", ")").replace("  ", " "),
            reason_key=reason_key,
            reason_data={
                "entity": name,
                "value": _rounded(deviation.value),
                "expected": _rounded(deviation.expected),
                "unit": unit,
                "hours": deviation.hours,
                "z": round(deviation.z, 1),
            },
            urgency=min(urgency, 1.0),
            importance=0.6 if daily else 0.5,
            actionable=False,
            areas=(entity.area,) if entity and entity.area else (),
            entity_ids=(reading.entity_id,),
            detected_at=snapshot.now,
        )
