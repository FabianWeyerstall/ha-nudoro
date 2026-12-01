"""The backtest replays the baseline over exported statistics."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
import importlib.util
import json
from pathlib import Path
import sys
from zoneinfo import ZoneInfo

import pytest

_PATH = Path(__file__).resolve().parent.parent / "tools" / "backtest.py"
_SPEC = importlib.util.spec_from_file_location("nudoro_backtest", _PATH)
backtest_module = importlib.util.module_from_spec(_SPEC)
sys.modules["nudoro_backtest"] = backtest_module
_SPEC.loader.exec_module(backtest_module)

BERLIN = ZoneInfo("Europe/Berlin")
START = datetime(2026, 1, 1, tzinfo=UTC)


def freezer_rows(days: int, broken_day: int | None = None) -> list[dict]:
    """A freezer at about 100 W, with one day at 300 W."""
    rows = []
    for index in range(days * 24):
        start = START + timedelta(hours=index)
        watts = 100 * (1 + [0, 3, -2, 5, -4, 1, -1, 2][index % 8] / 100)
        if broken_day is not None and index // 24 == broken_day:
            watts = 300
        rows.append({"start": start.isoformat(), "mean": watts})
    return rows


def test_counts_the_broken_day_once() -> None:
    values, aggregation = backtest_module.rows_to_values(freezer_rows(80, 70))
    results = backtest_module.backtest(values, BERLIN, "W", aggregation, [4.0])
    counts = results[4.0]
    assert counts.hours == 2  # the day starts and ends across local midnight
    assert counts.days >= 1
    assert counts.weeks == pytest.approx(24 / 7)
    assert counts.examples


def test_quiet_history_gives_nothing() -> None:
    values, aggregation = backtest_module.rows_to_values(freezer_rows(70))
    counts = backtest_module.backtest(values, BERLIN, "W", aggregation, [4.0])[4.0]
    assert (counts.hours, counts.days, counts.nights) == (0, 0, 0)


def test_meters_from_sums_and_epoch_times() -> None:
    rows = [
        {"start": int((START + timedelta(hours=i)).timestamp() * 1000), "sum": i * 0.5}
        for i in range(10)
    ]
    values, aggregation = backtest_module.rows_to_values(rows)
    assert aggregation.value == "change"
    assert [value.value for value in values] == [0.5] * 9


def test_command_line(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "stats.json"
    path.write_text(json.dumps({"sensor.freezer": freezer_rows(70)}))
    assert backtest_module.main([str(path), "--unit", "W", "--thresholds", "4"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["sensor.freezer"]["4.0"]["total"] == {
        "hours": 0,
        "days": 0,
        "nights": 0,
    }
