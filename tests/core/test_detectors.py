"""Tests for the five step-2 detectors."""

from __future__ import annotations

from datetime import timedelta

from custom_components.nudoro.core.detectors import DETECTOR_IDS, build_detectors
from custom_components.nudoro.core.detectors.device_health import (
    BatteryLowDetector,
    UnavailableDetector,
)
from custom_components.nudoro.core.detectors.openings import (
    NobodyHomeOpenDetector,
    OpenTooLongDetector,
    WindowRainDetector,
    open_openings,
)
from custom_components.nudoro.core.models import Category
from custom_components.nudoro.core.snapshot import EntitySnapshot

from .helpers import NOW, entity, snapshot

NONE: frozenset[str] = frozenset()


def keys(findings: list) -> list[str]:
    """Return the keys of findings."""
    return [finding.key for finding in findings]


def test_open_openings_covers_sensors_and_covers() -> None:
    """Contacts that are on and covers that are open both count."""
    snap = snapshot(
        entity("binary_sensor.window", "on", device_class="window"),
        entity("binary_sensor.closed", "off", device_class="window"),
        entity("cover.garage", "open", device_class="garage"),
        entity("cover.shutter", "open", device_class="shutter"),
    )
    assert [(e.entity_id, kind) for e, kind in open_openings(snap)] == [
        ("binary_sensor.window", "window"),
        ("cover.garage", "garage"),
    ]


class TestWindowRain:
    """Window open while rain approaches."""

    window = entity("binary_sensor.bath", "on", device_class="window", name="Bath")

    def test_reports_open_window_before_rain(self) -> None:
        """Rain in 20 minutes and an open window give one finding with a reason."""
        findings = WindowRainDetector().evaluate(
            snapshot(self.window, rain_in=timedelta(minutes=20)), NONE
        )
        assert keys(findings) == ["window_rain:binary_sensor.bath"]
        assert findings[0].reason_data == {"entity": "Bath", "minutes": 20}
        assert findings[0].category is Category.WEATHER_BUILDING

    def test_quiet_without_rain(self) -> None:
        """No rain, no finding."""
        assert WindowRainDetector().evaluate(snapshot(self.window), NONE) == []

    def test_ignores_doors(self) -> None:
        """Rain is about windows only."""
        door = entity("binary_sensor.door", "on", device_class="door")
        snap = snapshot(door, rain_in=timedelta(minutes=5))
        assert WindowRainDetector().evaluate(snap, NONE) == []

    def test_hysteresis_keeps_open_finding(self) -> None:
        """Rain drifting from 55 to 75 minutes does not close an open finding."""
        snap = snapshot(self.window, rain_in=timedelta(minutes=75))
        assert WindowRainDetector().evaluate(snap, NONE) == []
        open_keys = frozenset({"window_rain:binary_sensor.bath"})
        assert len(WindowRainDetector().evaluate(snap, open_keys)) == 1


class TestOpenTooLong:
    """Openings past their time limit."""

    def test_door_after_fifteen_minutes(self) -> None:
        """A door open for 20 minutes is a security finding."""
        door = entity(
            "binary_sensor.front",
            "on",
            device_class="door",
            since=timedelta(minutes=20),
        )
        findings = OpenTooLongDetector().evaluate(snapshot(door), NONE)
        assert keys(findings) == ["open_too_long:binary_sensor.front"]
        assert findings[0].category is Category.SECURITY

    def test_window_gets_more_time(self) -> None:
        """A window open for 20 minutes is fine, after 2 hours it is not."""
        short = entity(
            "binary_sensor.w", "on", device_class="window", since=timedelta(minutes=20)
        )
        long = entity(
            "binary_sensor.w", "on", device_class="window", since=timedelta(hours=2)
        )
        detector = OpenTooLongDetector()
        assert detector.evaluate(snapshot(short), NONE) == []
        findings = detector.evaluate(snapshot(long), NONE)
        assert findings[0].category is Category.WEATHER_BUILDING

    def test_longer_means_more_urgent(self) -> None:
        """Urgency grows with how far past the limit it is."""
        detector = OpenTooLongDetector()

        def urgency(minutes: int) -> float:
            door = entity(
                "cover.garage",
                "open",
                device_class="garage",
                since=timedelta(minutes=minutes),
            )
            return detector.evaluate(snapshot(door), NONE)[0].urgency

        assert urgency(60) > urgency(16)


class TestNobodyHomeOpen:
    """Everybody left with something open."""

    door = entity("binary_sensor.front", "on", device_class="door")

    def test_reports_when_everyone_is_away(self) -> None:
        """All persons away plus an open door is a security finding."""
        snap = snapshot(self.door, entity("person.a", "not_home"))
        findings = NobodyHomeOpenDetector().evaluate(snap, NONE)
        assert keys(findings) == ["nobody_home_open:binary_sensor.front"]
        assert findings[0].category is Category.SECURITY

    def test_quiet_when_someone_is_home(self) -> None:
        """One person at home is enough."""
        snap = snapshot(
            self.door, entity("person.a", "not_home"), entity("person.b", "home")
        )
        assert NobodyHomeOpenDetector().evaluate(snap, NONE) == []


class TestBatteryLow:
    """Batteries running low."""

    def test_below_threshold(self) -> None:
        """9 % is low, 50 % is not."""
        snap = snapshot(
            entity("sensor.low", "9", device_class="battery"),
            entity("sensor.ok", "50", device_class="battery"),
            entity("sensor.broken", "unavailable", device_class="battery"),
        )
        findings = BatteryLowDetector().evaluate(snap, NONE)
        assert keys(findings) == ["battery_low:sensor.low"]
        assert findings[0].category is Category.DEVICE_HEALTH

    def test_hysteresis(self) -> None:
        """At 17 % a new finding does not open, but an open one stays."""
        snap = snapshot(entity("sensor.b", "17", device_class="battery"))
        detector = BatteryLowDetector()
        assert detector.evaluate(snap, NONE) == []
        assert len(detector.evaluate(snap, frozenset({"battery_low:sensor.b"}))) == 1

    def test_binary_low_battery_flag(self) -> None:
        """A low-battery binary sensor that is on counts."""
        snap = snapshot(entity("binary_sensor.b", "on", device_class="battery"))
        assert keys(BatteryLowDetector().evaluate(snap, NONE)) == [
            "battery_low:binary_sensor.b"
        ]


class TestUnavailable:
    """Watched devices that stopped reporting."""

    def test_after_threshold_only(self) -> None:
        """Five hours unavailable is quiet, seven hours is reported."""
        detector = UnavailableDetector()
        recent = entity(
            "binary_sensor.leak",
            "unavailable",
            device_class="moisture",
            since=timedelta(hours=5),
        )
        old = entity(
            "binary_sensor.leak",
            "unavailable",
            device_class="moisture",
            since=timedelta(hours=7),
        )
        assert detector.evaluate(snapshot(recent), NONE) == []
        assert keys(detector.evaluate(snapshot(old), NONE)) == [
            "unavailable:binary_sensor.leak"
        ]

    def test_safety_sensors_matter_more(self) -> None:
        """A silent smoke detector is more important than a silent thermometer."""
        since = timedelta(hours=8)
        snap = snapshot(
            entity("binary_sensor.smoke", "unknown", device_class="smoke", since=since),
            entity(
                "sensor.temp", "unavailable", device_class="temperature", since=since
            ),
        )
        by_key = {f.key: f for f in UnavailableDetector().evaluate(snap, NONE)}
        assert (
            by_key["unavailable:binary_sensor.smoke"].importance
            > by_key["unavailable:sensor.temp"].importance
        )

    def test_unwatched_entities_are_ignored(self) -> None:
        """A random unavailable switch is not this detector's business."""
        snap = snapshot(
            entity("switch.x", "unavailable", since=timedelta(days=2)),
            entity(
                "sensor.power",
                "unavailable",
                device_class="power",
                since=timedelta(days=2),
            ),
        )
        assert UnavailableDetector().evaluate(snap, NONE) == []


def test_build_detectors_respects_selection_and_order() -> None:
    """Only enabled detectors are built, in the fixed order."""
    built = build_detectors(["unavailable", "window_rain"])
    assert [d.id for d in built] == ["window_rain", "unavailable"]
    assert [d.id for d in build_detectors(DETECTOR_IDS)] == list(DETECTOR_IDS)


class TestRechargeableBatteries:
    """Real cases from the first test run: what is and is not a finding."""

    def test_home_battery_storage_is_not_a_finding(self) -> None:
        """An empty home battery at night is normal (state of charge in name)."""
        snap = snapshot(
            entity(
                "sensor.gosungrow_virtual_5297167_14_1_1_p13141",
                "0",
                device_class="battery",
                name="Energy Storage System1 - Battery level (SOC)",
                unit="%",
                device_id="storage",
                platform="mqtt",
            )
        )
        assert BatteryLowDetector().evaluate(snap, NONE) == []

    def test_device_with_power_sensor_is_charged(self) -> None:
        """A battery on a device that also measures power is energy storage."""
        snap = snapshot(
            entity(
                "sensor.storage_battery",
                "3",
                device_class="battery",
                unit="%",
                device_id="inverter",
            ),
            entity(
                "sensor.storage_power",
                "-250",
                device_class="power",
                unit="W",
                device_id="inverter",
            ),
        )
        assert BatteryLowDetector().evaluate(snap, NONE) == []

    def test_phones_and_watches_are_not_findings(self) -> None:
        """Companion app batteries (phones, watches) are charged daily."""
        snap = snapshot(
            entity(
                "sensor.ina_io_series_8_battery",
                "0",
                device_class="battery",
                unit="%",
                platform="mobile_app",
            )
        )
        assert BatteryLowDetector().evaluate(snap, NONE) == []

    def test_charging_flag_marks_rechargeable(self) -> None:
        """A device with a charging sensor gets charged, not new cells."""
        snap = snapshot(
            entity(
                "sensor.vacuum_battery",
                "5",
                device_class="battery",
                unit="%",
                device_id="vacuum",
            ),
            entity(
                "binary_sensor.vacuum_charging",
                "off",
                device_class="battery_charging",
                device_id="vacuum",
            ),
        )
        assert BatteryLowDetector().evaluate(snap, NONE) == []

    def test_zigbee_remote_and_key_tracker_are_findings(self) -> None:
        """Coin cells in a remote and a key tracker are worth a finding."""
        snap = snapshot(
            entity(
                "sensor.lumi_lumi_remote_b486opcn01_battery",
                "0",
                device_class="battery",
                unit="%",
                device_id="remote",
                platform="zha",
            ),
            entity(
                "binary_sensor.fabian_schlusselbund_fabian_battery_low",
                "on",
                device_class="battery",
                device_id="keys",
            ),
        )
        assert sorted(keys(BatteryLowDetector().evaluate(snap, NONE))) == [
            "battery_low:binary_sensor.fabian_schlusselbund_fabian_battery_low",
            "battery_low:sensor.lumi_lumi_remote_b486opcn01_battery",
        ]

    def test_one_finding_per_device(self) -> None:
        """Two low batteries and a low flag on one device give one finding."""
        snap = snapshot(
            entity("sensor.a", "10", device_class="battery", device_id="d"),
            entity("sensor.b", "4", device_class="battery", device_id="d"),
            entity("binary_sensor.c", "on", device_class="battery", device_id="d"),
        )
        assert keys(BatteryLowDetector().evaluate(snap, NONE)) == [
            "battery_low:sensor.b"
        ]

    def test_voltage_readings_are_ignored(self) -> None:
        """A battery sensor in volts is no percentage."""
        snap = snapshot(entity("sensor.cell", "2.9", device_class="battery", unit="V"))
        assert BatteryLowDetector().evaluate(snap, NONE) == []


def test_unavailable_skips_phones_and_battery_sensors() -> None:
    """Phones drop out all the time; battery sensors are not watched at all."""
    since = timedelta(hours=12)
    snap = snapshot(
        entity(
            "binary_sensor.phone_door",
            "unavailable",
            device_class="door",
            platform="mobile_app",
            since=since,
        ),
        entity(
            "sensor.tracker_battery",
            "unavailable",
            device_class="battery",
            since=since,
        ),
    )
    assert UnavailableDetector().evaluate(snap, NONE) == []


def test_battery_hint_names_the_device() -> None:
    """The hint says "Key ring", not "Key ring Battery low"."""
    snap = snapshot(
        EntitySnapshot(
            entity_id="binary_sensor.keys_battery_low",
            state="on",
            last_changed=NOW,
            name="Key ring Battery low",
            device_class="battery",
            device_id="keys",
            device_name="Key ring",
        )
    )
    [finding] = BatteryLowDetector().evaluate(snap, NONE)
    assert finding.reason == "Key ring reports a low battery"
    assert finding.reason_data["entity"] == "Key ring"
