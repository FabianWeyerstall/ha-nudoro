"""Tests for the safety alarm and motion-while-away detectors."""

from __future__ import annotations

from datetime import timedelta

from custom_components.nudoro.core.detectors.security import (
    MotionWhileAwayDetector,
    SafetyAlarmDetector,
)
from custom_components.nudoro.core.engine import Engine
from custom_components.nudoro.core.models import DeliveryTier, Severity
from custom_components.nudoro.core.store import FindingStore

from .helpers import entity, snapshot


class TestSafetyAlarm:
    def test_alarm_is_critical(self) -> None:
        leak = entity(
            "binary_sensor.keller_wasser",
            "on",
            device_class="moisture",
            name="Keller Wasser",
        )
        [finding] = SafetyAlarmDetector().evaluate(snapshot(leak), frozenset())
        assert finding.severity is Severity.CRITICAL
        assert finding.reason_data["kind"] == "moisture"
        engine = Engine(FindingStore(), shadow_mode=False)
        [admitted] = engine.run(snapshot(leak), [SafetyAlarmDetector()]).new
        assert admitted.tier is DeliveryTier.IMMEDIATE

    def test_quiet(self) -> None:
        cases = [
            entity("binary_sensor.smoke", "off", device_class="smoke"),
            entity("binary_sensor.smoke", "unavailable", device_class="smoke"),
            entity("binary_sensor.door", "on", device_class="door"),
        ]
        for case in cases:
            assert SafetyAlarmDetector().evaluate(snapshot(case), frozenset()) == []


class TestMotionAway:
    def test_motion_while_away(self) -> None:
        motion = entity("binary_sensor.flur_motion", "on", device_class="motion")
        away = entity("person.a", "not_home")
        [finding] = MotionWhileAwayDetector().evaluate(
            snapshot(motion, away), frozenset()
        )
        assert finding.key == "motion_away:binary_sensor.flur_motion"

    def test_quiet_cases(self) -> None:
        detector = MotionWhileAwayDetector()
        away = entity("person.a", "not_home")
        home = entity("person.a", "home")
        motion = entity("binary_sensor.flur_motion", "on", device_class="motion")
        cases = [
            snapshot(motion, home),
            snapshot(motion),  # no persons at all
            snapshot(
                entity("binary_sensor.garten_motion", "on", device_class="motion"), away
            ),
            snapshot(
                entity(
                    "binary_sensor.front_camera_motion", "on", device_class="motion"
                ),
                away,
            ),
            snapshot(
                entity("binary_sensor.x", "on", device_class="motion", area="Terrasse"),
                away,
            ),
        ]
        for case in cases:
            assert detector.evaluate(case, frozenset()) == []

    def test_lingers_only_when_already_open(self) -> None:
        detector = MotionWhileAwayDetector()
        away = entity("person.a", "not_home")
        ended = entity(
            "binary_sensor.flur_motion",
            "off",
            device_class="motion",
            since=timedelta(minutes=5),
        )
        key = "motion_away:binary_sensor.flur_motion"
        assert detector.evaluate(snapshot(ended, away), frozenset()) == []
        assert len(detector.evaluate(snapshot(ended, away), frozenset({key}))) == 1
        old = entity(
            "binary_sensor.flur_motion",
            "off",
            device_class="motion",
            since=timedelta(minutes=30),
        )
        assert detector.evaluate(snapshot(old, away), frozenset({key})) == []


def test_rain_sensor_is_no_leak() -> None:
    """A weather station's rain sensor uses the moisture class too."""
    for rain in (
        entity(
            "binary_sensor.wetterstation_regnerisch",
            "on",
            device_class="moisture",
            name="Wetterstation regnerisch",
        ),
        entity("binary_sensor.x", "on", device_class="moisture", area="Garten"),
        entity("binary_sensor.rain_sensor", "on", device_class="moisture"),
    ):
        assert SafetyAlarmDetector().evaluate(snapshot(rain), frozenset()) == []
