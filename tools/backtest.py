"""Replay the baseline detector over exported long-term statistics.

Before choosing thresholds, see how many findings Nudoro would have raised in
the past. Export hourly statistics from Home Assistant (for example through
MCP, or the developer tools' WebSocket command
``recorder/statistics_during_period`` with ``period: hour`` and
``types: [mean, change]``) into a JSON file, then run:

    python tools/backtest.py statistics.json --tz Europe/Berlin

The file may map statistic IDs to row lists (the WebSocket answer) or be a
single row list. Rows need ``start`` (ISO text, or epoch seconds or
milliseconds) and ``mean``, ``change`` or ``sum``.

The script needs no Home Assistant: it loads Nudoro's core directly. For every
day it rebuilds the profile from the eight weeks before yesterday, exactly as
the integration does each night, and counts findings per threshold.
"""

from __future__ import annotations

import argparse
from bisect import bisect_left
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta, tzinfo
import importlib
import json
from pathlib import Path
import sys
from typing import Any
from zoneinfo import ZoneInfo

_CORE_PARENT = Path(__file__).resolve().parent.parent / "custom_components" / "nudoro"
if str(_CORE_PARENT) not in sys.path:
    sys.path.insert(0, str(_CORE_PARENT))
baseline = importlib.import_module("core.baseline")

DEFAULT_THRESHOLDS = (3.0, 3.5, 4.0, 5.0)


@dataclass
class Counts:
    """Findings that would have opened, by kind."""

    hours: int = 0
    days: int = 0
    nights: int = 0
    weeks: float = 0.0
    examples: list[str] = field(default_factory=list)

    def per_week(self) -> dict[str, float]:
        """Return the counts per week of history."""
        weeks = max(self.weeks, 1e-9)
        return {
            "hours": round(self.hours / weeks, 2),
            "days": round(self.days / weeks, 2),
            "nights": round(self.nights / weeks, 2),
        }


def _parse_start(raw: Any) -> datetime:
    if isinstance(raw, int | float):
        seconds = raw / 1000 if raw > 1e11 else raw
        return datetime.fromtimestamp(seconds, UTC)
    parsed = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def rows_to_values(
    rows: Iterable[Mapping[str, Any]],
) -> tuple[list[Any], Any]:
    """Turn exported rows into hourly values and pick the aggregation."""
    items = sorted(rows, key=lambda row: _parse_start(row["start"]))
    if any(row.get("mean") is not None for row in items):
        aggregation = baseline.Aggregation.MEAN
        values = [
            baseline.HourValue(_parse_start(row["start"]), float(row["mean"]))
            for row in items
            if row.get("mean") is not None
        ]
        return values, aggregation
    aggregation = baseline.Aggregation.CHANGE
    values = []
    previous_sum: float | None = None
    for row in items:
        if row.get("change") is not None:
            values.append(
                baseline.HourValue(_parse_start(row["start"]), float(row["change"]))
            )
        elif row.get("sum") is not None:
            current = float(row["sum"])
            if previous_sum is not None:
                values.append(
                    baseline.HourValue(
                        _parse_start(row["start"]), current - previous_sum
                    )
                )
            previous_sum = current
    return values, aggregation


def _midnight(day: date, tz: tzinfo) -> datetime:
    return datetime.combine(day, time(), tzinfo=tz).astimezone(UTC)


def backtest(
    values: Sequence[Any],
    tz: tzinfo,
    unit: str | None,
    aggregation: Any,
    thresholds: Sequence[float] = DEFAULT_THRESHOLDS,
    *,
    hours: int = 3,
    night_check: bool = True,
) -> dict[float, Counts]:
    """Count the findings each threshold would have opened."""
    results = {threshold: Counts() for threshold in thresholds}
    if not values:
        return results
    first_day = values[0].start.astimezone(tz).date()
    last_day = values[-1].start.astimezone(tz).date()
    start_day = first_day + timedelta(days=baseline.LOOKBACK.days + 1)
    for counts in results.values():
        counts.weeks = max((last_day - start_day).days + 1, 0) / 7
    starts = [item.start for item in values]
    day = start_day
    while day <= last_day:
        profile_end = _midnight(day - timedelta(days=1), tz)
        profile_start = profile_end - baseline.LOOKBACK
        day_end = _midnight(day + timedelta(days=1), tz)
        first = bisect_left(starts, profile_start)
        middle = bisect_left(starts, profile_end)
        last = bisect_left(starts, day_end)
        history = values[first:middle]
        recent_all = values[middle:last]
        profile = baseline.build_profile(history, tz, unit, aggregation)
        for threshold, counts in results.items():
            _check_day(
                counts,
                profile,
                recent_all,
                day,
                tz,
                unit,
                aggregation,
                threshold,
                hours,
                night_check,
            )
        day += timedelta(days=1)
    return results


def _check_day(
    counts: Counts,
    profile: Any,
    recent_all: list[Any],
    day: date,
    tz: tzinfo,
    unit: str | None,
    aggregation: Any,
    threshold: float,
    hours: int,
    night_check: bool,
) -> None:
    open_hourly = False
    for hour in range(24):
        now = _midnight(day, tz) + timedelta(hours=hour, minutes=30)
        recent = tuple(
            item for item in recent_all if item.start < now - timedelta(minutes=30)
        )
        reading = baseline.BaselineReading(
            entity_id="x",
            aggregation=aggregation,
            unit=unit,
            profile=profile,
            recent=recent,
        )
        found = baseline.hourly_deviation(
            reading,
            now,
            tz,
            hours=hours,
            threshold=threshold * 0.75 if open_hourly else threshold,
        )
        if found is not None and not open_hourly:
            counts.hours += 1
            if len(counts.examples) < 5:
                when = now.astimezone(tz)
                counts.examples.append(
                    f"{when:%Y-%m-%d %H:00} {found.value:.3g} {unit or ''}"
                    f" (normal {found.expected:.3g})"
                )
        open_hourly = found is not None
    noon = _midnight(day, tz) + timedelta(hours=12)
    reading = baseline.BaselineReading(
        entity_id="x",
        aggregation=aggregation,
        unit=unit,
        profile=profile,
        recent=tuple(recent_all),
    )
    if baseline.daily_deviation(reading, noon, tz, threshold=threshold - 0.5):
        counts.days += 1
    if night_check and baseline.night_deviation(
        reading, noon, tz, threshold=threshold - 0.5
    ):
        counts.nights += 1


def _load(path: Path) -> dict[str, list[Mapping[str, Any]]]:
    data = json.loads(path.read_text())
    if isinstance(data, list):
        return {path.stem: data}
    if isinstance(data, dict) and "result" in data and isinstance(data["result"], dict):
        data = data["result"]
    return {key: rows for key, rows in data.items() if isinstance(rows, list)}


def main(argv: Sequence[str] | None = None) -> int:
    """Run the backtest from the command line."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("file", type=Path, help="exported hourly statistics (JSON)")
    parser.add_argument("--tz", default="Europe/Berlin", help="the home's time zone")
    parser.add_argument("--unit", help="unit of all series, e.g. W or kWh")
    parser.add_argument(
        "--thresholds",
        default=",".join(str(t) for t in DEFAULT_THRESHOLDS),
        help="comma-separated hourly thresholds in spreads",
    )
    args = parser.parse_args(argv)
    tz = ZoneInfo(args.tz)
    thresholds = [float(value) for value in args.thresholds.split(",")]
    report: dict[str, Any] = {}
    for statistic_id, rows in _load(args.file).items():
        values, aggregation = rows_to_values(rows)
        results = backtest(values, tz, args.unit, aggregation, thresholds)
        report[statistic_id] = {
            str(threshold): {
                "per_week": counts.per_week(),
                "total": {
                    "hours": counts.hours,
                    "days": counts.days,
                    "nights": counts.nights,
                },
                "examples": counts.examples,
            }
            for threshold, counts in results.items()
        }
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
