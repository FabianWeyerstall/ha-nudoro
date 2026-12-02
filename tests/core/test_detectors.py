"""Tests for the five step-2 detectors."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

from custom_components.nudoro.core.detectors import DETECTOR_IDS, build_detectors
from custom_components.nudoro.core.detectors.device_health import (
    BatteryLowDetector,
    UnavailableDetector,
    find_outages,
)
from custom_components.nudoro.core.detectors.openings import (
    NobodyHomeOpenDetector,
    OpenTooLongDetector,
    WindowRainDetector,
    open_openings,
)
from custom_components.nudoro.core.models import Category, Finding
from custom_components.nudoro.core.snapshot import (
    EntitySnapshot,
    HouseSnapshot,
    learn_open_habit,
)
from custom_components.nudoro.core.texts import digest_lines, finding_text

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


class TestOutage:
    """Many devices of one integration offline together: one finding."""

    def zigbee(
        self, down: int, total: int = 8, since: timedelta = timedelta(minutes=30)
    ):
        return [
            entity(
                f"binary_sensor.fenster_{i}",
                "unavailable" if i < down else "off",
                device_class="window",
                since=since + timedelta(seconds=20 * i)
                if i < down
                else timedelta(hours=3),
                platform="zha",
                device_id=f"zha_{i}",
                area="Bad" if i % 2 else "Flur",
            )
            for i in range(total)
        ]

    def test_coordinator_down_is_one_finding(self) -> None:
        snap = snapshot(*self.zigbee(down=6, since=timedelta(hours=7)))
        findings = UnavailableDetector().evaluate(snap, NONE)
        assert [f.key for f in findings] == ["unavailable:integration:zha"]
        [finding] = findings
        assert finding.reason_data == {
            "source": "Zigbee (ZHA)",
            "count": 6,
            "total": 8,
            "minutes": 421,
        }
        assert set(finding.areas) == {"Bad", "Flur"}
        assert len(finding.entity_ids) == 6
        assert finding_text(finding, "de").startswith(
            "Zigbee (ZHA): 6 von 8 Geräten seit 7 h gleichzeitig nicht erreichbar"
        )

    def test_reported_after_a_quarter_hour(self) -> None:
        early = snapshot(*self.zigbee(down=6, since=timedelta(minutes=5)))
        assert UnavailableDetector().evaluate(early, NONE) == []
        later = snapshot(*self.zigbee(down=6, since=timedelta(minutes=20)))
        assert len(UnavailableDetector().evaluate(later, NONE)) == 1

    def test_one_or_two_devices_are_no_outage(self) -> None:
        snap = snapshot(*self.zigbee(down=2, since=timedelta(hours=7)))
        assert find_outages(snap) == {}
        # They are still reported one by one after six hours.
        assert len(UnavailableDetector().evaluate(snap, NONE)) == 2

    def test_devices_dropping_out_at_different_times(self) -> None:
        spread = [
            entity(
                f"binary_sensor.fenster_{i}",
                "unavailable",
                device_class="window",
                since=timedelta(hours=7 + 2 * i),
                platform="zha",
                device_id=f"zha_{i}",
            )
            for i in range(4)
        ]
        assert find_outages(snapshot(*spread)) == {}

    def test_helpers_and_unknown_states_do_not_count(self) -> None:
        templates = [
            entity(
                f"sensor.calc_{i}",
                "unavailable",
                device_class="power",
                since=timedelta(hours=1),
                platform="template",
            )
            for i in range(6)
        ]
        unknown = [
            entity(
                f"sensor.temp_{i}",
                "unknown",
                device_class="temperature",
                since=timedelta(hours=1),
                platform="esphome",
                device_id=f"esp_{i}",
            )
            for i in range(6)
        ]
        assert find_outages(snapshot(*templates, *unknown)) == {}


class TestLearnedOpenTimes:
    """How long a window or door usually stays open is learned per opening."""

    def history(self, minutes: list[int]) -> list[tuple]:
        changes, start = [], NOW - timedelta(days=20)
        for i, length in enumerate(minutes):
            opened = start + timedelta(hours=8 * i)
            changes += [(opened, "on"), (opened + timedelta(minutes=length), "off")]
        return changes

    def test_learning_from_history(self) -> None:
        habit = learn_open_habit(self.history([5, 6, 8, 10, 12, 7, 9, 11, 6, 20]))
        assert habit.count == 10
        assert habit.ready
        assert habit.usual == timedelta(minutes=20)
        assert habit.limit() == timedelta(minutes=30)

    def test_bounces_and_lost_contact_do_not_count(self) -> None:
        changes = [
            (NOW - timedelta(hours=3), "on"),
            (NOW - timedelta(hours=3) + timedelta(seconds=5), "off"),
            (NOW - timedelta(hours=2), "on"),
            (NOW - timedelta(hours=1), "unavailable"),
            (NOW - timedelta(minutes=30), "on"),
        ]
        assert learn_open_habit(changes).count == 0

    def test_open_longer_than_usual(self) -> None:
        habit = learn_open_habit(self.history([5, 6, 8, 10, 12, 7, 9, 11, 6, 20]))
        bath = entity(
            "binary_sensor.fenster_bad",
            "on",
            device_class="window",
            since=timedelta(minutes=31),
            name="Fenster Bad",
        )
        snap = HouseSnapshot(
            now=NOW, entities=(bath,), open_habits={bath.entity_id: habit}
        )
        [finding] = OpenTooLongDetector().evaluate(snap, NONE)
        assert finding.reason_data == {
            "entity": "Fenster Bad",
            "minutes": 31,
            "usual": 20,
        }
        assert finding_text(finding, "de") == (
            "Fenster Bad ist seit 31 min offen, üblich sind bis 20 min"
        )
        # A fixed wait time wins over what was learned.
        fixed = OpenTooLongDetector(fixed=frozenset({"window"}))
        assert fixed.evaluate(snap, NONE) == []

    def test_a_door_usually_open_long_is_left_alone(self) -> None:
        habit = learn_open_habit(
            self.history([120, 180, 150, 200, 90, 240, 100, 160, 130, 170])
        )
        terrace = entity(
            "binary_sensor.terrassentuer",
            "on",
            device_class="door",
            since=timedelta(hours=2),
        )
        snap = HouseSnapshot(
            now=NOW, entities=(terrace,), open_habits={terrace.entity_id: habit}
        )
        assert OpenTooLongDetector().evaluate(snap, NONE) == []
        # Without enough history the fixed 15 minutes apply.
        assert len(OpenTooLongDetector().evaluate(snapshot(terrace), NONE)) == 1

    def test_opened_by_an_automation_or_a_person(self) -> None:
        roof = replace(
            entity(
                "cover.dachfenster",
                "open",
                device_class="window",
                since=timedelta(hours=3),
            ),
            origin="automation",
            origin_name="Nachts lüften",
        )
        assert OpenTooLongDetector().evaluate(snapshot(roof), NONE) == []
        garage = replace(
            entity(
                "cover.garage",
                "open",
                device_class="garage",
                since=timedelta(minutes=20),
                name="Garagentor",
            ),
            origin="person",
            origin_name="Ina",
        )
        [finding] = OpenTooLongDetector().evaluate(snapshot(garage), NONE)
        assert finding_text(finding, "en") == (
            "Garagentor has been open for 20 min (opened by Ina)"
        )


class TestOneFindingPerDevice:
    """A device that drops out is one finding, not one per entity."""

    def test_unavailable_device(self) -> None:
        parts = [
            replace(
                entity(
                    f"sensor.flur_{kind}",
                    "unavailable",
                    device_class=kind,
                    since=timedelta(hours=8),
                    device_id="flur",
                    platform="zha",
                ),
                device_name="Klima Flur",
            )
            for kind in ("temperature", "humidity")
        ]
        lonely = entity(
            "binary_sensor.keller",
            "unavailable",
            device_class="door",
            since=timedelta(hours=7),
        )
        findings = UnavailableDetector().evaluate(snapshot(*parts, lonely), NONE)
        assert sorted(f.key for f in findings) == [
            "unavailable:binary_sensor.keller",
            "unavailable:device:flur",
        ]
        device = next(f for f in findings if f.key.endswith(":flur"))
        assert device.entity_ids == ("sensor.flur_temperature", "sensor.flur_humidity")
        assert finding_text(device, "de") == (
            "Klima Flur meldet sich seit 8 h nicht (2 Entitäten)"
        )


def test_brief_lists_silent_devices_together() -> None:
    """Several silent devices are one line in the daily brief."""
    silent = [
        Finding(
            key=f"unavailable:{i}",
            detector="unavailable",
            category=Category.DEVICE_HEALTH,
            reason="silent",
            reason_key="unavailable",
            reason_data={"entity": f"Sensor {i}", "hours": 7},
        )
        for i in range(7)
    ]
    door = Finding(
        key="open_too_long:door",
        detector="open_too_long",
        category=Category.SECURITY,
        reason="open",
        reason_key="open_too_long",
        reason_data={"entity": "Haustür", "minutes": 20},
    )
    lines = digest_lines([silent[0], door, *silent[1:]], "de")
    assert lines == [
        "7 Geräte melden sich nicht: "
        "Sensor 0, Sensor 1, Sensor 2, Sensor 3, Sensor 4 +2",
        "Haustür ist seit 20 min offen",
    ]
    assert digest_lines(silent[:1], "en") == ["Sensor 0 has not reported for 7 h"]
