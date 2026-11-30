"""Tests for the finding data model."""

from __future__ import annotations

import pytest

from custom_components.nudoro.core.models import Category, Finding, FindingStatus


def make_finding(**overrides: object) -> Finding:
    """Create a valid finding, with any field overridden."""
    values: dict[str, object] = {
        "key": "window_rain:binary_sensor.bathroom_window",
        "detector": "window_rain",
        "category": Category.WEATHER_BUILDING,
        "reason": "Rain in 20 min, bathroom window open",
    }
    values.update(overrides)
    return Finding(**values)  # type: ignore[arg-type]


def test_new_finding_starts_detected_with_history() -> None:
    """A new finding is detected and has that recorded."""
    finding = make_finding()
    assert finding.status is FindingStatus.DETECTED
    assert finding.history == [(finding.detected_at, FindingStatus.DETECTED)]


@pytest.mark.parametrize("field", ["urgency", "importance"])
@pytest.mark.parametrize("value", [-0.1, 1.1])
def test_out_of_range_values_are_rejected(field: str, value: float) -> None:
    """Urgency and importance must stay between 0 and 1."""
    with pytest.raises(ValueError, match=field):
        make_finding(**{field: value})


def test_reason_is_required() -> None:
    """No reason, no hint."""
    with pytest.raises(ValueError, match="reason"):
        make_finding(reason="")


def test_key_is_required() -> None:
    """Without a key, duplicates cannot be detected."""
    with pytest.raises(ValueError, match="key"):
        make_finding(key="")
