"""Tests for the heating detectors."""

from __future__ import annotations

from datetime import timedelta

from custom_components.nudoro.core.detectors.heating import (
    HeatingIneffectiveDetector,
    HeatingWindowDetector,
    is_heating,
)
from custom_components.nudoro.core.snapshot import EntitySnapshot

from .helpers import NOW, entity, snapshot


def thermostat(
    *,
    action: str | None = "heating",
    current: float = 18.0,
    target: float = 21.0,
    state: str = "heat",
    area: str | None = "Bad",
    at=NOW,
) -> EntitySnapshot:
    """The bathroom thermostat."""
    extra = {"current_temperature": current, "temperature": target}
    if action is not None:
        extra["hvac_action"] = action
    return EntitySnapshot(
        "climate.bad",
        state,
        at - timedelta(hours=5),
        name="Bad Heizung",
        area=area,
        extra=extra,
    )


def window(open_for: timedelta, area: str = "Bad") -> EntitySnapshot:
    """The bathroom window, open for ``open_for``."""
    return entity(
        "binary_sensor.bad_fenster",
        "on",
        device_class="window",
        since=open_for,
        name="Badfenster",
        area=area,
    )


class TestIsHeating:
    def test_hvac_action_decides(self) -> None:
        assert is_heating(thermostat(action="heating"))
        assert not is_heating(thermostat(action="idle"))

    def test_without_hvac_action(self) -> None:
        assert is_heating(thermostat(action=None, current=19, target=21))
        assert not is_heating(thermostat(action=None, current=20.8, target=21))
        assert not is_heating(thermostat(action=None, state="off"))


class TestHeatingWindow:
    def test_open_window_while_heating(self) -> None:
        [finding] = HeatingWindowDetector().evaluate(
            snapshot(thermostat(), window(timedelta(minutes=25))), frozenset()
        )
        assert finding.key == "heating_window:climate.bad"
        assert finding.reason_data == {
            "entity": "Bad Heizung",
            "area": "Bad",
            "window": "Badfenster",
            "minutes": 25,
        }
        assert finding.entity_ids == ("climate.bad", "binary_sensor.bad_fenster")

    def test_quiet_cases(self) -> None:
        detector = HeatingWindowDetector()
        cases = [
            snapshot(thermostat(), window(timedelta(minutes=5))),
            snapshot(thermostat(action="idle"), window(timedelta(minutes=30))),
            snapshot(thermostat(), window(timedelta(minutes=30), area="Küche")),
            snapshot(thermostat(area=None), window(timedelta(minutes=30))),
        ]
        for case in cases:
            assert detector.evaluate(case, frozenset()) == []


class TestHeatingIneffective:
    def test_heating_in_vain(self) -> None:
        detector = HeatingIneffectiveDetector()
        assert detector.evaluate(snapshot(thermostat(current=18.0)), frozenset()) == []
        later = NOW + timedelta(hours=2, minutes=5)
        [finding] = detector.evaluate(
            snapshot(thermostat(current=18.1, at=later), now=later), frozenset()
        )
        assert finding.key == "heating_ineffective:climate.bad"
        assert finding.reason_data == {
            "entity": "Bad",
            "hours": 2,
            "current": 18.1,
            "target": 21.0,
        }

    def test_room_warms_up(self) -> None:
        detector = HeatingIneffectiveDetector()
        detector.evaluate(snapshot(thermostat(current=18.0)), frozenset())
        later = NOW + timedelta(hours=3)
        assert (
            detector.evaluate(
                snapshot(thermostat(current=19.0, at=later), now=later), frozenset()
            )
            == []
        )

    def test_a_pause_starts_over(self) -> None:
        detector = HeatingIneffectiveDetector()
        detector.evaluate(snapshot(thermostat()), frozenset())
        pause = NOW + timedelta(hours=1)
        detector.evaluate(
            snapshot(thermostat(action="idle", at=pause), now=pause), frozenset()
        )
        later = NOW + timedelta(hours=2, minutes=30)
        assert (
            detector.evaluate(snapshot(thermostat(at=later), now=later), frozenset())
            == []
        )
