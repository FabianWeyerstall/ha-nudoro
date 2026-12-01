"""Tests for normal values and the baseline detector."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from custom_components.nudoro.core.baseline import (
    BASELINE_LABEL,
    Aggregation,
    BaselineReading,
    HourValue,
    Profile,
    baseline_aggregation,
    build_profile,
    daily_deviation,
    hourly_deviation,
    spread_of,
)
from custom_components.nudoro.core.detectors.baseline import BaselineDetector
from custom_components.nudoro.core.engine import Engine
from custom_components.nudoro.core.models import Category, DeliveryTier
from custom_components.nudoro.core.snapshot import (
    IGNORE_LABEL,
    EntitySnapshot,
    HouseSnapshot,
)
from custom_components.nudoro.core.store import FindingStore

BERLIN = ZoneInfo("Europe/Berlin")
# Tuesday 2 Dec 2026, 14:30 in Berlin.
NOW = datetime(2026, 12, 2, 13, 30, tzinfo=UTC)


def hours(start: datetime, values: list[float]) -> list[HourValue]:
    """Return consecutive hours starting at ``start``."""
    return [
        HourValue(start=start + timedelta(hours=index), value=value)
        for index, value in enumerate(values)
    ]


def freezer_history(days: int = 56, watts: float = 100.0) -> list[HourValue]:
    """A freezer drawing about ``watts`` W, up to 5 % noisy, every hour."""
    end = datetime(2026, 12, 1, 0, 0, tzinfo=BERLIN).astimezone(UTC)
    start = end - timedelta(days=days)
    noise = [0, 3, -2, 5, -4, 1, -1, 2]
    return [
        HourValue(
            start=start + timedelta(hours=index),
            value=watts * (1 + noise[index % len(noise)] / 100),
        )
        for index in range(days * 24)
    ]


def recent(values: list[float], end: datetime = NOW) -> tuple[HourValue, ...]:
    """Completed hours ending just before ``end`` (the current hour)."""
    last_start = end.replace(minute=0, second=0, microsecond=0) - timedelta(hours=1)
    first = last_start - timedelta(hours=len(values) - 1)
    return tuple(hours(first, values))


def reading(
    history: list[HourValue],
    last_hours: tuple[HourValue, ...],
    *,
    unit: str = "W",
    aggregation: Aggregation = Aggregation.MEAN,
    entity_id: str = "sensor.freezer_power",
) -> BaselineReading:
    """Build a reading the detector sees."""
    return BaselineReading(
        entity_id=entity_id,
        aggregation=aggregation,
        unit=unit,
        profile=build_profile(history, BERLIN, unit, aggregation),
        recent=last_hours,
    )


def house(*readings: BaselineReading, entities=()) -> HouseSnapshot:
    """A home that only has baselines."""
    return HouseSnapshot(
        now=NOW,
        entities=tuple(entities),
        baselines={r.entity_id: r for r in readings},
        timezone=BERLIN,
    )


class TestSpread:
    def test_median_and_robust_sigma(self) -> None:
        spread = spread_of([10, 11, 9, 10, 10, 100], floor=0)
        assert spread is not None
        assert spread.median == 10
        # One wild value barely moves the spread.
        assert spread.sigma < 2

    def test_floors(self) -> None:
        spread = spread_of([50, 50, 50, 50], floor=0)
        assert spread is not None
        # Never smaller than 10 % of the median.
        assert spread.sigma == pytest.approx(5)
        assert spread_of([1, 1, 1], floor=15).sigma == 15

    def test_empty(self) -> None:
        assert spread_of([], floor=1) is None


class TestProfile:
    def test_slots_by_day_type_and_local_hour(self) -> None:
        profile = build_profile(freezer_history(), BERLIN, "W", Aggregation.MEAN)
        assert profile.ready
        assert (False, 14) in profile.hourly
        assert (True, 3) in profile.hourly
        assert profile.hourly[(False, 14)].median == pytest.approx(100, abs=5)
        assert profile.daily[False].median == pytest.approx(100.5, abs=1)

    def test_learning_phase(self) -> None:
        profile = build_profile(freezer_history(days=5), BERLIN, "W", Aggregation.MEAN)
        assert not profile.ready
        assert not Profile().ready

    def test_meters_sum_per_day(self) -> None:
        values = freezer_history(days=14, watts=0.06)  # kWh per hour
        profile = build_profile(values, BERLIN, "kWh", Aggregation.CHANGE)
        assert profile.daily[False].median == pytest.approx(1.447, abs=0.05)


class TestDeviation:
    def test_three_hours_high(self) -> None:
        item = reading(freezer_history(), recent([180, 190, 200]))
        deviation = hourly_deviation(item, NOW, BERLIN, hours=3, threshold=4)
        assert deviation is not None
        assert deviation.direction == 1
        assert deviation.hours == 3
        assert deviation.value == pytest.approx(190)
        assert deviation.expected == pytest.approx(100, abs=5)

    def test_low(self) -> None:
        item = reading(freezer_history(), recent([0, 0, 0]))
        deviation = hourly_deviation(item, NOW, BERLIN, hours=3, threshold=4)
        assert deviation is not None
        assert deviation.direction == -1

    def test_one_normal_hour_breaks_it(self) -> None:
        item = reading(freezer_history(), recent([180, 100, 200]))
        assert hourly_deviation(item, NOW, BERLIN, hours=3, threshold=4) is None

    def test_mixed_directions_do_not_count(self) -> None:
        item = reading(freezer_history(), recent([180, 0, 200]))
        assert hourly_deviation(item, NOW, BERLIN, hours=3, threshold=4) is None

    def test_small_absolute_change_does_not_count(self) -> None:
        # A lamp: 2 W normally, 6 W now. Many spreads, but not worth a word.
        history = freezer_history(watts=2.0)
        history = [HourValue(h.start, 2.0) for h in history]
        item = reading(history, recent([6, 6, 6]))
        assert hourly_deviation(item, NOW, BERLIN, hours=3, threshold=4) is None

    def test_stale_or_gappy_data(self) -> None:
        stale = reading(
            freezer_history(), recent([180, 190, 200], NOW - timedelta(hours=5))
        )
        assert hourly_deviation(stale, NOW, BERLIN, hours=3, threshold=4) is None
        last = recent([180, 190, 200])
        gappy = reading(
            freezer_history(),
            (last[0], last[2]),
        )
        assert hourly_deviation(gappy, NOW, BERLIN, hours=2, threshold=4) is None

    def test_not_while_learning(self) -> None:
        item = reading(freezer_history(days=5), recent([180, 190, 200]))
        assert hourly_deviation(item, NOW, BERLIN, hours=3, threshold=4) is None

    def test_yesterday_as_a_whole(self) -> None:
        values = freezer_history(days=56, watts=0.06)
        yesterday_start = datetime(2026, 12, 1, 0, 0, tzinfo=BERLIN).astimezone(UTC)
        item = reading(
            values,
            tuple(hours(yesterday_start, [0.12] * 24)),
            unit="kWh",
            aggregation=Aggregation.CHANGE,
        )
        deviation = daily_deviation(item, NOW, BERLIN, threshold=3.5)
        assert deviation is not None
        assert deviation.direction == 1
        assert deviation.value == pytest.approx(2.88)
        assert deviation.expected == pytest.approx(1.447, abs=0.05)

    def test_normal_yesterday(self) -> None:
        values = freezer_history(days=56, watts=0.06)
        yesterday_start = datetime(2026, 12, 1, 0, 0, tzinfo=BERLIN).astimezone(UTC)
        item = reading(
            values,
            tuple(hours(yesterday_start, [0.061] * 24)),
            unit="kWh",
            aggregation=Aggregation.CHANGE,
        )
        assert daily_deviation(item, NOW, BERLIN, threshold=3.5) is None


class TestSelection:
    @staticmethod
    def sensor(
        entity_id: str,
        *,
        device_class: str | None = "power",
        state_class: str | None = "measurement",
        name: str = "",
        labels: frozenset[str] = frozenset(),
        device_id: str | None = None,
    ) -> EntitySnapshot:
        return EntitySnapshot(
            entity_id=entity_id,
            state="10",
            last_changed=NOW,
            name=name,
            device_class=device_class,
            state_class=state_class,
            labels=labels,
            device_id=device_id,
        )

    def test_consumption_is_watched(self) -> None:
        snap = HouseSnapshot(now=NOW)
        assert (
            baseline_aggregation(self.sensor("sensor.freezer_power"), snap)
            is Aggregation.MEAN
        )
        energy = self.sensor(
            "sensor.freezer_energy",
            device_class="energy",
            state_class="total_increasing",
        )
        assert baseline_aggregation(energy, snap) is Aggregation.CHANGE

    @pytest.mark.parametrize(
        ("entity_id", "name"),
        [
            ("sensor.pv_power", "PV Leistung"),
            ("sensor.solar_production", ""),
            ("sensor.einspeisung", "Netzeinspeisung"),
            ("sensor.batteriespeicher_leistung", ""),
            ("sensor.grid_power", ""),
            ("sensor.wallbox_power", ""),
        ],
    )
    def test_generation_and_storage_are_left_out(
        self, entity_id: str, name: str
    ) -> None:
        snap = HouseSnapshot(now=NOW)
        assert baseline_aggregation(self.sensor(entity_id, name=name), snap) is None

    def test_storage_device_is_left_out(self) -> None:
        power = self.sensor("sensor.unit_power", device_id="dev1")
        storage = self.sensor(
            "sensor.unit_stored", device_class="energy_storage", device_id="dev1"
        )
        snap = HouseSnapshot(now=NOW, entities=(power, storage))
        assert baseline_aggregation(power, snap) is None

    def test_label_opts_in_and_out(self) -> None:
        snap = HouseSnapshot(now=NOW)
        pressure = self.sensor("sensor.pressure", device_class="pressure")
        assert baseline_aggregation(pressure, snap) is None
        labelled = self.sensor(
            "sensor.pressure",
            device_class="pressure",
            labels=frozenset({BASELINE_LABEL}),
        )
        assert baseline_aggregation(labelled, snap) is Aggregation.MEAN
        # The label also brings back a sensor the name heuristics left out.
        pv = self.sensor("sensor.pv_power", labels=frozenset({BASELINE_LABEL}))
        assert baseline_aggregation(pv, snap) is Aggregation.MEAN
        ignored = self.sensor("sensor.fridge_power", labels=frozenset({IGNORE_LABEL}))
        assert baseline_aggregation(ignored, snap) is None

    @pytest.mark.parametrize(
        ("entity_id", "name", "sibling", "watched"),
        [
            ("sensor.wohnzimmer_temperatur", "Wohnzimmer Temperatur", "humidity", True),
            ("sensor.gefriertruhe_temperatur", "Gefriertruhe", "battery", True),
            ("sensor.bad_luftfeuchte", "Bad Feuchte", None, True),
            ("sensor.aussentemperatur", "Außentemperatur", "humidity", False),
            ("sensor.wetterstation_temperature", "Wetterstation", "humidity", False),
            ("sensor.pool_temperatur", "Pool Wasser", "battery", False),
            ("sensor.esp32_chip_temperature", "", "humidity", False),
            # Appliances, by name or by a power meter on the device.
            ("sensor.bambulab_x1c_bed_temperature", "Druckbett", None, False),
            ("sensor.backofen_garraumtemperatur", "Backofen", None, False),
            ("sensor.kueche_geraet_temperatur", "Gerät", "power", False),
            # Mains-powered room thermometers, as on a floor heating.
            ("sensor.bad_fussboden_temperatur", "Bad Raumtemperatur", "room", True),
            # Set points are no measurements.
            ("sensor.bambulab_zieltemperatur", "Zieltemperatur", "humidity", False),
        ],
    )
    def test_indoor_climate_by_default(
        self, entity_id: str, name: str, sibling: str | None, watched: bool
    ) -> None:
        device_class = "humidity" if "feuchte" in entity_id else "temperature"
        sensor = self.sensor(
            entity_id, device_class=device_class, name=name, device_id="dev"
        )
        others = []
        if sibling == "room":
            # No siblings at all, but placed in a room.
            sensor = EntitySnapshot(
                sensor.entity_id,
                "21",
                NOW,
                name=name,
                device_class="temperature",
                state_class="measurement",
                device_id="dev",
                area="Bad",
            )
        elif sibling:
            others.append(
                self.sensor("sensor.sibling", device_class=sibling, device_id="dev")
            )
        snap = HouseSnapshot(now=NOW, entities=(sensor, *others))
        assert (baseline_aggregation(sensor, snap) is not None) is watched

    def test_thermostat_devices_count_as_rooms(self) -> None:
        sensor = self.sensor(
            "sensor.schlueter_bad_temperature",
            device_class="temperature",
            device_id="t",
        )
        thermostat = EntitySnapshot("climate.schlueter_bad", "heat", NOW, device_id="t")
        snap = HouseSnapshot(now=NOW, entities=(sensor, thermostat))
        assert baseline_aggregation(sensor, snap) is Aggregation.MEAN

    def test_duplicates_and_inverters_stay_out(self) -> None:
        snap = HouseSnapshot(now=NOW)
        meter = EntitySnapshot(
            "sensor.heizung_pro_tag",
            "5",
            NOW,
            device_class="energy",
            state_class="total_increasing",
            platform="utility_meter",
        )
        assert baseline_aggregation(meter, snap) is None
        sungrow = self.sensor(
            "sensor.gosungrow_5297167_actual_energy",
            device_class="energy",
            state_class="total_increasing",
        )
        assert baseline_aggregation(sungrow, snap) is None

    def test_weather_platforms_and_diagnostics_stay_out(self) -> None:
        snap = HouseSnapshot(now=NOW)
        weather = EntitySnapshot(
            "sensor.home_temperature",
            "5",
            NOW,
            device_class="temperature",
            state_class="measurement",
            platform="met",
        )
        assert baseline_aggregation(weather, snap) is None
        diagnostic = EntitySnapshot(
            "sensor.plug_power",
            "5",
            NOW,
            device_class="power",
            state_class="measurement",
            entity_category="diagnostic",
        )
        assert baseline_aggregation(diagnostic, snap) is None
        garden_room = EntitySnapshot(
            "sensor.room_temperature",
            "5",
            NOW,
            device_class="temperature",
            state_class="measurement",
            area="Garten",
        )
        assert baseline_aggregation(garden_room, snap) is None

    def test_needs_statistics(self) -> None:
        snap = HouseSnapshot(now=NOW)
        assert (
            baseline_aggregation(self.sensor("sensor.x", state_class=None), snap)
            is None
        )
        binary = EntitySnapshot("binary_sensor.x", "on", NOW, state_class="measurement")
        assert baseline_aggregation(binary, snap) is None


class TestDetector:
    def test_reports_and_closes_with_hysteresis(self) -> None:
        entity = EntitySnapshot(
            "sensor.freezer_power",
            "190",
            NOW,
            name="Freezer",
            device_class="power",
            area="Basement",
        )
        detector = BaselineDetector()
        high = reading(freezer_history(), recent([180, 190, 200]))
        findings = detector.evaluate(house(high, entities=[entity]), frozenset())
        assert len(findings) == 1
        finding = findings[0]
        assert finding.key == "baseline:sensor.freezer_power"
        assert finding.reason_key == "baseline_high"
        assert finding.category is Category.ENERGY
        assert finding.areas == ("Basement",)
        assert finding.reason_data["entity"] == "Freezer"
        assert finding.reason_data["unit"] == "W"
        assert finding.reason.startswith("Freezer: 3 h well above normal (190")

        # Weaker, but still off: stays open only because it already is.
        weaker = reading(freezer_history(), recent([152, 152, 152]))
        assert detector.evaluate(house(weaker), frozenset()) == []
        assert len(detector.evaluate(house(weaker), frozenset({finding.key}))) == 1

    def test_caps_the_number_of_findings(self) -> None:
        detector = BaselineDetector(max_findings=2)
        readings = [
            reading(
                freezer_history(),
                recent([170 + i * 50] * 3),
                entity_id=f"sensor.p{i}",
            )
            for i in range(4)
        ]
        findings = detector.evaluate(house(*readings), frozenset())
        assert [f.entity_ids[0] for f in findings] == ["sensor.p3", "sensor.p2"]
        # An open one stays even when stronger ones arrive.
        kept = detector.evaluate(house(*readings), frozenset({"baseline:sensor.p0"}))
        assert {f.entity_ids[0] for f in kept} == {
            "sensor.p3",
            "sensor.p2",
            "sensor.p0",
        }

    def test_engine_tiers(self) -> None:
        engine = Engine(FindingStore(), shadow_mode=False)
        high = reading(freezer_history(), recent([180, 190, 200]))
        result = engine.run(house(high), [BaselineDetector()])
        assert result.new[0].tier is DeliveryTier.DIGEST


class TestNight:
    def house_history(self) -> list[HourValue]:
        """Base load about 150 W at night, more during the day."""
        values = []
        for item in freezer_history():
            local = item.start.astimezone(BERLIN)
            watts = 150 if local.hour < 6 else 600
            values.append(HourValue(item.start, watts * item.value / 100))
        return values

    def last_night(self, watts: float) -> tuple[HourValue, ...]:
        start = datetime(2026, 12, 2, 0, 0, tzinfo=BERLIN).astimezone(UTC)
        return tuple(hours(start, [watts] * 6))

    def entity(self) -> EntitySnapshot:
        return EntitySnapshot(
            "sensor.house_power", "500", NOW, name="Haus", device_class="power"
        )

    def test_base_load_rise(self) -> None:
        item = reading(
            self.house_history(), self.last_night(260), entity_id="sensor.house_power"
        )
        assert item.profile.night is not None
        assert item.profile.night.median == pytest.approx(144, abs=5)
        findings = BaselineDetector().evaluate(
            house(item, entities=[self.entity()]), frozenset()
        )
        night = [f for f in findings if f.key.startswith("baseline_night:")]
        assert len(night) == 1
        assert night[0].reason_key == "baseline_night_high"
        assert night[0].reason_data["value"] == 260

    def test_lower_or_normal_base_load_is_fine(self) -> None:
        for watts in (150, 40):
            item = reading(
                self.house_history(),
                self.last_night(watts),
                entity_id="sensor.house_power",
            )
            findings = BaselineDetector().evaluate(
                house(item, entities=[self.entity()]), frozenset()
            )
            assert not [f for f in findings if f.key.startswith("baseline_night:")]

    def test_only_for_electricity(self) -> None:
        item = reading(
            self.house_history(), self.last_night(260), entity_id="sensor.house_power"
        )
        water = EntitySnapshot("sensor.house_power", "1", NOW, device_class="water")
        findings = BaselineDetector().evaluate(
            house(item, entities=[water]), frozenset()
        )
        assert not [f for f in findings if f.key.startswith("baseline_night:")]


class TestNoiseFilters:
    def test_seen_before_is_not_reported(self) -> None:
        """A lamp used now and then: today's use happened in the history too."""
        history = []
        for item in freezer_history():
            # Usually off, but on some evenings for three hours at 200 W.
            day = item.start.astimezone(BERLIN)
            on = day.day % 9 == 0 and 11 <= day.hour <= 13
            history.append(HourValue(item.start, 200.0 if on else 0.0))
        item = reading(history, recent([200, 200, 200]), entity_id="sensor.lamp")
        assert hourly_deviation(item, NOW, BERLIN, hours=3, threshold=4) is None
        # Something it never did before still counts.
        item = reading(history, recent([600, 600, 600]), entity_id="sensor.lamp")
        assert hourly_deviation(item, NOW, BERLIN, hours=3, threshold=4) is not None

    def test_one_finding_per_device(self) -> None:
        power = EntitySnapshot(
            "sensor.wp_power", "900", NOW, device_class="power", device_id="wp"
        )
        energy = EntitySnapshot(
            "sensor.wp_energy", "1", NOW, device_class="energy", device_id="wp"
        )
        readings = [
            reading(
                freezer_history(), recent([400, 400, 400]), entity_id=power.entity_id
            ),
            reading(
                freezer_history(), recent([300, 300, 300]), entity_id=energy.entity_id
            ),
        ]
        findings = BaselineDetector().evaluate(
            house(*readings, entities=[power, energy]), frozenset()
        )
        assert [f.key for f in findings] == ["baseline:sensor.wp_power"]
        # The open one stays, even if the other is stronger now.
        findings = BaselineDetector().evaluate(
            house(*readings, entities=[power, energy]),
            frozenset({"baseline:sensor.wp_energy"}),
        )
        assert [f.key for f in findings] == ["baseline:sensor.wp_energy"]

    def test_heating_only_by_weather(self) -> None:
        pump = EntitySnapshot(
            "sensor.waermepumpe_leistung", "900", NOW, device_class="power"
        )
        item = reading(
            freezer_history(), recent([400, 400, 400]), entity_id=pump.entity_id
        )
        assert (
            BaselineDetector().evaluate(house(item, entities=[pump]), frozenset()) == []
        )
