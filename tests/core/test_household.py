"""Tests for the appliance and daily-run detectors."""

from __future__ import annotations

from datetime import timedelta

from custom_components.nudoro.core.detectors.household import (
    APPLIANCE_LABEL,
    DAILY_RUN_LABEL,
    ApplianceDoneDetector,
    ExpectedRunMissingDetector,
    is_appliance,
)
from custom_components.nudoro.core.snapshot import IGNORE_LABEL

from .helpers import NOW, entity, snapshot

WASHER = "sensor.waschmaschine_leistung"


def washer(watts: float, at, **kwargs):
    """The washing machine's power sensor at time ``at``."""
    return entity(
        WASHER,
        str(watts),
        device_class="power",
        unit="W",
        name="Waschmaschine Leistung",
        now=at,
        **kwargs,
    )


def run(detector: ApplianceDoneDetector, profile: list[tuple[int, float]]):
    """Feed (minute, watts) readings and return the last findings."""
    findings = []
    for minute, watts in profile:
        at = NOW + timedelta(minutes=minute)
        findings = detector.evaluate(snapshot(washer(watts, at), now=at), frozenset())
    return findings


class TestApplianceDone:
    def test_a_full_programme(self) -> None:
        detector = ApplianceDoneDetector()
        readings = [(0, 2), (1, 2000), (20, 300), (40, 8), (45, 400), (60, 150)]
        assert run(detector, readings) == []
        findings = run(detector, [(70, 1), (72, 1)])
        assert findings == []
        [finding] = run(detector, [(76, 1)])
        assert finding.key == f"appliance_done:{WASHER}"
        assert finding.reason_key == "appliance_done"
        assert finding.detected_at == NOW + timedelta(minutes=70)

    def test_stays_open_then_closes(self) -> None:
        detector = ApplianceDoneDetector()
        run(detector, [(0, 2000), (30, 1), (36, 1)])
        assert len(run(detector, [(200, 1)])) == 1
        assert run(detector, [(300, 1)]) == []

    def test_next_run_ends_it(self) -> None:
        detector = ApplianceDoneDetector()
        run(detector, [(0, 2000), (30, 1), (36, 1)])
        assert run(detector, [(40, 2000), (55, 2000)]) == []

    def test_short_spikes_are_no_run(self) -> None:
        detector = ApplianceDoneDetector()
        assert run(detector, [(0, 1500), (3, 1), (10, 1), (20, 1)]) == []

    def test_kilowatts(self) -> None:
        detector = ApplianceDoneDetector()
        at = NOW
        for minute, kw in [(0, 2.0), (20, 0.001), (26, 0.001)]:
            at = NOW + timedelta(minutes=minute)
            findings = detector.evaluate(
                snapshot(
                    entity(WASHER, str(kw), device_class="power", unit="kW", now=at),
                    now=at,
                ),
                frozenset(),
            )
        assert len(findings) == 1

    def test_which_sensors_count(self) -> None:
        assert is_appliance(washer(1, NOW))
        assert is_appliance(
            entity("sensor.plug_3_power", "1", device_class="power", name="Dryer power")
        )
        assert is_appliance(
            entity(
                "sensor.plug_4_power",
                "1",
                device_class="power",
                labels=frozenset({APPLIANCE_LABEL}),
            )
        )
        assert not is_appliance(entity("sensor.tv_power", "1", device_class="power"))
        assert not is_appliance(washer(1, NOW, labels=frozenset({IGNORE_LABEL})))
        assert not is_appliance(
            entity("sensor.waschmaschine_energy", "1", device_class="energy")
        )


class TestExpectedRunMissing:
    def pump(self, state: str, idle: timedelta, **kwargs):
        return entity(
            "switch.poolpumpe",
            state,
            since=idle,
            name="Poolpumpe",
            labels=frozenset({DAILY_RUN_LABEL}),
            **kwargs,
        )

    def test_off_for_more_than_a_day(self) -> None:
        detector = ExpectedRunMissingDetector()
        [finding] = detector.evaluate(
            snapshot(self.pump("off", timedelta(hours=30))), frozenset()
        )
        assert finding.reason_key == "expected_run_missing"
        assert finding.reason_data == {"entity": "Poolpumpe", "hours": 30}

    def test_quiet_cases(self) -> None:
        detector = ExpectedRunMissingDetector()
        cases = [
            self.pump("off", timedelta(hours=20)),
            self.pump("on", timedelta(hours=40)),
            self.pump("unavailable", timedelta(hours=40)),
            entity("switch.other", "off", since=timedelta(hours=40)),
        ]
        for case in cases:
            assert detector.evaluate(snapshot(case), frozenset()) == []

    def test_power_sensor_at_zero(self) -> None:
        detector = ExpectedRunMissingDetector()
        idle = entity(
            "sensor.pump_power",
            "0",
            device_class="power",
            since=timedelta(hours=27),
            labels=frozenset({DAILY_RUN_LABEL}),
        )
        assert len(detector.evaluate(snapshot(idle), frozenset())) == 1
        running = entity(
            "sensor.pump_power",
            "350",
            device_class="power",
            since=timedelta(hours=27),
            labels=frozenset({DAILY_RUN_LABEL}),
        )
        assert detector.evaluate(snapshot(running), frozenset()) == []


class TestStale:
    def sensor(self, silent: timedelta, **kwargs):
        from custom_components.nudoro.core.snapshot import (
            EntitySnapshot,
        )

        defaults = {
            "entity_id": "sensor.bad_temperatur",
            "state": "21.5",
            "last_changed": NOW - timedelta(days=3),
            "last_reported": NOW - silent,
            "name": "Bad Temperatur",
            "device_class": "temperature",
            "state_class": "measurement",
            "device_id": "dev",
            "device_name": "Bad Thermometer",
        }
        defaults.update(kwargs)
        return EntitySnapshot(**defaults)

    def battery(self):
        return entity(
            "sensor.bad_battery", "80", device_class="battery", device_id="dev"
        )

    def test_stuck_battery_sensor(self) -> None:
        from custom_components.nudoro.core.detectors.device_health import (
            StaleDetector,
        )

        detector = StaleDetector()
        [finding] = detector.evaluate(
            snapshot(self.sensor(timedelta(hours=13)), self.battery()), frozenset()
        )
        assert finding.reason_key == "stale"
        assert finding.reason_data == {"entity": "Bad Thermometer", "hours": 13}

    def test_quiet_cases(self) -> None:
        from custom_components.nudoro.core.detectors.device_health import (
            StaleDetector,
        )

        detector = StaleDetector()
        cases = [
            # Reported recently, although the value did not change.
            snapshot(self.sensor(timedelta(hours=1)), self.battery()),
            # Mains powered: no battery entity on the device.
            snapshot(self.sensor(timedelta(hours=20))),
            # Unavailable is the other detector's job.
            snapshot(
                self.sensor(timedelta(hours=20), state="unavailable"), self.battery()
            ),
            snapshot(
                self.sensor(timedelta(hours=20), device_class="power"), self.battery()
            ),
        ]
        for case in cases:
            assert detector.evaluate(case, frozenset()) == []


class TestCoolingContinuous:
    def feed(self, detector, profile):
        """Feed (minute, watts) readings of the freezer; return the last findings."""
        findings = []
        for minute, watts in profile:
            at = NOW + timedelta(minutes=minute)
            freezer = entity(
                "sensor.gefriertruhe_leistung",
                str(watts),
                device_class="power",
                name="Gefriertruhe",
                now=at,
            )
            findings = detector.evaluate(snapshot(freezer, now=at), frozenset())
        return findings

    def test_learns_cycles_then_reports_a_long_run(self) -> None:
        from custom_components.nudoro.core.detectors.household import (
            CoolingContinuousDetector,
        )

        detector = CoolingContinuousDetector()
        # Six normal cycles: 20 min on, 40 min off.
        profile = []
        for cycle in range(6):
            start = cycle * 60
            profile += [(start, 80), (start + 20, 2)]
        assert self.feed(detector, profile) == []
        # Now it does not stop: 3 x 20 min is less than 90 min, so 90 min count.
        assert self.feed(detector, [(400, 80), (460, 80)]) == []
        [finding] = self.feed(detector, [(491, 80)])
        assert finding.reason_key == "cooling_continuous"
        assert finding.reason_data == {"entity": "Gefriertruhe", "minutes": 91}

    def test_unlearned_needs_four_hours(self) -> None:
        from custom_components.nudoro.core.detectors.household import (
            CoolingContinuousDetector,
        )

        detector = CoolingContinuousDetector()
        assert self.feed(detector, [(0, 80), (200, 80)]) == []
        assert len(self.feed(detector, [(241, 80)])) == 1
