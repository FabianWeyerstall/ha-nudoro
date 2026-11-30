"""Tests for the home snapshot and the rain forecast reader."""

from __future__ import annotations

from datetime import timedelta

import pytest

from custom_components.nudoro.core.snapshot import IGNORE_LABEL
from custom_components.nudoro.core.weather import rain_expected_in

from .helpers import NOW, entity, snapshot


def test_ignore_label_hides_entity() -> None:
    """Entities labelled nudoro_ignore never reach a detector."""
    snap = snapshot(
        entity("binary_sensor.a", "on", device_class="window"),
        entity(
            "binary_sensor.b",
            "on",
            device_class="window",
            labels=frozenset({IGNORE_LABEL}),
        ),
    )
    assert [e.entity_id for e in snap.relevant(["binary_sensor"])] == [
        "binary_sensor.a"
    ]


def test_relevant_filters_domain_and_class() -> None:
    """Only the asked domains and device classes come back."""
    snap = snapshot(
        entity("binary_sensor.window", "on", device_class="window"),
        entity("binary_sensor.motion", "on", device_class="motion"),
        entity("sensor.window", "1", device_class="window"),
    )
    found = snap.relevant(["binary_sensor"], ["window"])
    assert [e.entity_id for e in found] == ["binary_sensor.window"]


@pytest.mark.parametrize(
    ("states", "expected"),
    [
        ((), False),  # no persons: never "nobody home"
        (("not_home", "not_home"), True),
        (("not_home", "home"), False),
        (("not_home", "unknown"), False),  # unknown location is not "away"
        (("work",), True),  # a zone other than home counts as away
    ],
)
def test_nobody_home(states: tuple[str, ...], expected: bool) -> None:
    """Nobody is home only if every person is known to be away."""
    persons = [entity(f"person.p{i}", state) for i, state in enumerate(states)]
    assert snapshot(*persons).nobody_home is expected


def test_numeric_state() -> None:
    """Numbers parse, everything else is None."""
    assert entity("sensor.x", "12.5").numeric == 12.5
    assert entity("sensor.x", "unavailable").numeric is None


def _hour(offset_hours: float, **values: object) -> dict[str, object]:
    return {"datetime": (NOW + timedelta(hours=offset_hours)).isoformat(), **values}


def test_rain_by_condition() -> None:
    """A rainy hour within the horizon counts, with the time until it starts."""
    forecast = [
        _hour(0, condition="cloudy"),
        _hour(1, condition="rainy"),
    ]
    assert rain_expected_in(forecast, NOW) == timedelta(hours=1)


def test_rain_by_probability() -> None:
    """A high precipitation probability counts as rain."""
    forecast = [_hour(0, condition="cloudy", precipitation_probability=80)]
    assert rain_expected_in(forecast, NOW) == timedelta(0)


def test_no_rain_beyond_horizon() -> None:
    """Rain later than the horizon is ignored."""
    forecast = [_hour(1, condition="sunny"), _hour(3, condition="pouring")]
    assert rain_expected_in(forecast, NOW) is None


def test_current_condition_means_now() -> None:
    """If it is raining right now, rain is expected in zero minutes."""
    assert rain_expected_in([], NOW, current_condition="pouring") == timedelta(0)


def test_past_hours_and_bad_entries_are_skipped() -> None:
    """Hours already over and entries without a time are ignored."""
    forecast = [
        _hour(-2, condition="rainy"),
        {"condition": "rainy"},
        {"datetime": "not a time", "condition": "rainy"},
        _hour(0.5, condition="sunny"),
    ]
    assert rain_expected_in(forecast, NOW) is None
