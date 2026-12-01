"""Tests for the finding store, the engine and the shadow summary."""

from __future__ import annotations

from datetime import timedelta

import pytest

from custom_components.nudoro.core.detectors import DETECTOR_IDS, build_detectors
from custom_components.nudoro.core.engine import Engine
from custom_components.nudoro.core.models import (
    Category,
    DeliveryTier,
    FeedbackKind,
    Finding,
    FindingStatus,
    ProposedAction,
)
from custom_components.nudoro.core.report import (
    detector_stats,
    shadow_summary,
    visible_open_findings,
)
from custom_components.nudoro.core.snapshot import HouseSnapshot
from custom_components.nudoro.core.store import (
    FindingStore,
    finding_from_dict,
    finding_to_dict,
)

from .helpers import NOW, entity, snapshot
from .test_models import make_finding

WINDOW_OPEN = entity("binary_sensor.bath", "on", device_class="window", name="Bath")
WINDOW_SHUT = entity("binary_sensor.bath", "off", device_class="window", name="Bath")
RAIN = timedelta(minutes=15)


class BrokenDetector:
    """A detector that always fails."""

    id = "broken"

    def evaluate(self, snapshot: HouseSnapshot, open_keys: frozenset[str]) -> list:
        """Raise, like a bug would."""
        raise RuntimeError("boom")


class TestStore:
    """The finding store."""

    def test_one_open_finding_per_key(self) -> None:
        """Adding the same situation twice returns the first finding."""
        store = FindingStore()
        first = store.add(make_finding())
        second = store.add(make_finding())
        assert second is first
        assert len(store) == 1

    def test_close_and_reopen(self) -> None:
        """After closing, the same key can open a new finding."""
        store = FindingStore()
        first = store.add(make_finding())
        store.close(first.key, NOW)
        assert first.status is FindingStatus.CLOSED
        assert first.closed_at == NOW
        second = store.add(make_finding())
        assert second is not first
        assert store.reports_since(first.key, NOW - timedelta(days=1)) == 2

    def test_prune_drops_old_closed_findings(self) -> None:
        """Closed findings past retention go, open ones stay."""
        store = FindingStore()
        old = store.add(make_finding(key="old", detected_at=NOW - timedelta(days=40)))
        store.close(old.key, NOW - timedelta(days=39))
        store.add(make_finding(key="open", detected_at=NOW - timedelta(days=40)))
        assert store.prune(NOW) == 1
        assert [f.key for f in store] == ["open"]

    def test_prune_caps_total(self) -> None:
        """Beyond the cap, the oldest closed findings go first."""
        store = FindingStore()
        for i in range(5):
            finding = store.add(
                make_finding(key=f"k{i}", detected_at=NOW + timedelta(minutes=i))
            )
            store.close(finding.key, NOW + timedelta(minutes=i))
        store.prune(NOW, max_findings=2)
        assert [f.key for f in store] == ["k3", "k4"]

    def test_round_trip(self) -> None:
        """A finding survives serialization unchanged."""
        finding = make_finding(
            proposed_action=ProposedAction(
                "cover", "close_cover", "cover.bath", {"x": 1}
            ),
            reason_key="window_rain",
            reason_data={"minutes": 15},
        )
        finding.score = 0.8
        finding.tier = DeliveryTier.IMMEDIATE
        finding.shadow = True
        restored = finding_from_dict(finding_to_dict(finding))
        assert finding_to_dict(restored) == finding_to_dict(finding)

    def test_store_round_trip_skips_broken_entries(self) -> None:
        """A damaged entry in storage does not take the rest down."""
        store = FindingStore()
        store.add(make_finding())
        data = store.to_dict()
        data["findings"].append({"key": "broken"})
        restored = FindingStore.from_dict(data)
        assert len(restored) == 1
        assert restored.open_keys() == store.open_keys()


class TestEngine:
    """The engine."""

    def test_shadow_mode_records_without_delivering(self) -> None:
        """In shadow mode a finding is scored, tiered and discarded as shadow."""
        engine = Engine(FindingStore(), shadow_mode=True)
        result = engine.run(
            snapshot(WINDOW_OPEN, rain_in=RAIN), build_detectors(["window_rain"])
        )
        [finding] = result.new
        assert finding.shadow
        assert finding.status is FindingStatus.DISCARDED
        assert finding.tier is DeliveryTier.IMMEDIATE
        assert [s for _, s in finding.history] == [
            FindingStatus.DETECTED,
            FindingStatus.SCORED,
            FindingStatus.DISCARDED,
        ]

    def test_same_situation_is_not_reported_twice(self) -> None:
        """Running again with nothing changed adds nothing."""
        engine = Engine(FindingStore())
        detectors = build_detectors(["window_rain"])
        snap = snapshot(WINDOW_OPEN, rain_in=RAIN)
        engine.run(snap, detectors)
        assert not engine.run(snap, detectors).changed

    def test_finding_closes_when_condition_clears(self) -> None:
        """Shutting the window closes the finding."""
        engine = Engine(FindingStore())
        detectors = build_detectors(["window_rain"])
        engine.run(snapshot(WINDOW_OPEN, rain_in=RAIN), detectors)
        later = NOW + timedelta(minutes=5)
        result = engine.run(snapshot(WINDOW_SHUT, rain_in=RAIN, now=later), detectors)
        [closed] = result.closed
        assert closed.status is FindingStatus.CLOSED
        assert closed.closed_at == later

    def test_repeat_scores_lower(self) -> None:
        """The same situation again within a day scores lower."""
        engine = Engine(FindingStore())
        detectors = build_detectors(["window_rain"])
        first = engine.run(snapshot(WINDOW_OPEN, rain_in=RAIN), detectors).new[0]
        engine.run(snapshot(WINDOW_SHUT, rain_in=RAIN), detectors)
        second = engine.run(snapshot(WINDOW_OPEN, rain_in=RAIN), detectors).new[0]
        assert second.score is not None and first.score is not None
        assert second.score < first.score

    def test_live_mode_routes_by_tier(self) -> None:
        """Outside shadow mode, digest findings are collected for the brief."""
        engine = Engine(FindingStore(), shadow_mode=False)
        battery = entity("sensor.b", "9", device_class="battery")
        [finding] = engine.run(snapshot(battery), build_detectors(["battery_low"])).new
        assert finding.tier is DeliveryTier.DIGEST
        assert finding.status is FindingStatus.COLLECTED
        assert not finding.shadow

    def test_disabled_detector_closes_its_findings(self) -> None:
        """Switching a detector off closes what it had reported."""
        engine = Engine(FindingStore())
        snap = snapshot(WINDOW_OPEN, rain_in=RAIN)
        engine.run(snap, build_detectors(["window_rain"]))
        result = engine.run(snap, build_detectors([]))
        assert [f.key for f in result.closed] == ["window_rain:binary_sensor.bath"]

    def test_broken_detector_does_not_stop_others(self) -> None:
        """A failing detector is reported, the rest still runs."""
        engine = Engine(FindingStore())
        detectors = [BrokenDetector(), *build_detectors(["window_rain"])]
        result = engine.run(snapshot(WINDOW_OPEN, rain_in=RAIN), detectors)
        assert result.failed_detectors == ["broken"]
        assert len(result.new) == 1

    def test_all_detectors_on_a_busy_home(self) -> None:
        """Every detector fires once on a home with one problem of each kind."""
        snap = snapshot(
            entity(
                "binary_sensor.bath",
                "on",
                device_class="window",
                since=timedelta(hours=3),
            ),
            entity("sensor.battery", "5", device_class="battery"),
            entity(
                "binary_sensor.leak",
                "unavailable",
                device_class="moisture",
                since=timedelta(hours=9),
            ),
            entity("person.a", "not_home"),
            entity("binary_sensor.smoke", "on", device_class="smoke"),
            entity("binary_sensor.hall_motion", "on", device_class="motion"),
            rain_in=RAIN,
        )
        result = Engine(FindingStore()).run(snap, build_detectors(DETECTOR_IDS))
        # The baseline detector needs statistics, which this home has none of.
        assert {f.detector for f in result.new} == set(DETECTOR_IDS) - {
            "baseline",
            "appliance_done",
            "expected_run_missing",
            "stale",
            "heating_window",
            "heating_ineffective",
            "cooling_continuous",
        }


def test_shadow_summary_and_visible_findings() -> None:
    """The summary counts shadow findings; silent discards stay hidden."""
    store = FindingStore()
    engine = Engine(store, shadow_mode=True)
    engine.run(snapshot(WINDOW_OPEN, rain_in=RAIN), build_detectors(["window_rain"]))
    summary = shadow_summary(store, NOW)
    assert summary["count"] == 1
    assert summary["by_tier"] == {"immediate": 1}
    assert summary["by_detector"] == {"window_rain": 1}
    assert summary["entries"][0]["key"] == "window_rain:binary_sensor.bath"
    assert len(visible_open_findings(store, NOW)) == 1

    silent = Finding(
        key="silent",
        detector="x",
        category=make_finding().category,
        reason="below threshold",
        status=FindingStatus.DISCARDED,
    )
    store.add(silent)
    assert len(visible_open_findings(store, NOW)) == 1


class TestFeedback:
    """Rating, acknowledging and snoozing findings."""

    def _engine_with_finding(self) -> tuple[Engine, Finding]:
        engine = Engine(FindingStore())
        result = engine.run(
            snapshot(WINDOW_OPEN, rain_in=RAIN), build_detectors(["window_rain"])
        )
        return engine, result.new[0]

    def test_acknowledged_finding_is_hidden_and_not_reported_again(self) -> None:
        """'Got it' hides the finding while the window stays open."""
        engine, finding = self._engine_with_finding()
        engine.store.acknowledge(finding.uid, NOW)
        assert visible_open_findings(engine.store, NOW) == []
        later = NOW + timedelta(minutes=10)
        result = engine.run(
            snapshot(WINDOW_OPEN, rain_in=RAIN, now=later),
            build_detectors(["window_rain"]),
        )
        assert not result.changed

    def test_snoozed_finding_comes_back(self) -> None:
        """'Later' hides the finding only until the given time."""
        engine, finding = self._engine_with_finding()
        engine.store.snooze(finding.uid, NOW + timedelta(hours=1))
        assert visible_open_findings(engine.store, NOW) == []
        assert visible_open_findings(engine.store, NOW + timedelta(hours=2)) == [
            finding
        ]

    def test_feedback_counts_per_detector(self) -> None:
        """Verdicts show up in the detector statistics and can be cleared."""
        engine, finding = self._engine_with_finding()
        engine.store.set_feedback(finding.uid, FeedbackKind.ANNOYING, NOW)
        assert detector_stats(engine.store, NOW)["window_rain"] == {
            "total": 1,
            "open": 1,
            "helpful": 0,
            "annoying": 1,
            "unrated": 0,
        }
        engine.store.set_feedback(finding.uid, None, NOW)
        assert finding.feedback is None
        assert detector_stats(engine.store, NOW)["window_rain"]["unrated"] == 1

    def test_unknown_finding_raises(self) -> None:
        """Acting on a finding that does not exist is an error."""
        with pytest.raises(KeyError):
            FindingStore().acknowledge("nope@2026-01-01T00:00:00+00:00", NOW)

    def test_verdicts_survive_storage(self) -> None:
        """Feedback, acknowledgement and snooze are saved."""
        engine, finding = self._engine_with_finding()
        engine.store.set_feedback(finding.uid, FeedbackKind.HELPFUL, NOW)
        engine.store.acknowledge(finding.uid, NOW)
        restored = FindingStore.from_dict(engine.store.to_dict())
        again = restored.find(finding.uid)
        assert again is not None
        assert again.feedback is FeedbackKind.HELPFUL
        assert again.acknowledged_at == NOW


def test_ratings_change_the_next_score() -> None:
    """A window rated annoying twice scores lower the next time it opens."""
    store = FindingStore()
    engine = Engine(store, shadow_mode=False, novelty_window=timedelta(0))
    detectors = build_detectors(["nobody_home_open"])
    away = entity("person.a", "not_home")

    def open_and_close(at):
        door = entity("binary_sensor.door", "on", device_class="door", now=at)
        [finding] = engine.run(snapshot(door, away, now=at), detectors).new
        engine.run(snapshot(away, now=at + timedelta(minutes=1)), detectors)
        return finding

    first = open_and_close(NOW)
    for day in (1, 2):
        rated = open_and_close(NOW + timedelta(days=day))
        store.set_feedback(rated.uid, FeedbackKind.ANNOYING, NOW + timedelta(days=day))
    later = open_and_close(NOW + timedelta(days=3))
    assert later.score < first.score * 0.6


def test_missing_data_does_not_close_findings() -> None:
    """While an entity is unavailable, its finding stays open."""
    store = FindingStore()
    engine = Engine(store, shadow_mode=True)
    detectors = build_detectors(["battery_low"])
    low = entity("sensor.remote_battery", "5", device_class="battery", unit="%")
    [finding] = engine.run(snapshot(low), detectors).new
    gone = entity("sensor.remote_battery", "unavailable", device_class="battery")
    assert engine.run(snapshot(gone), detectors).closed == []
    assert finding.is_open
    # Held detectors keep their findings too.
    assert (
        engine.run(snapshot(), detectors, hold=frozenset({"battery_low"})).closed == []
    )
    assert finding.is_open
    assert engine.run(snapshot(), detectors).closed == [finding]


def test_discards_are_not_shown_as_open() -> None:
    store = FindingStore()
    engine = Engine(store, shadow_mode=True)
    finding = make_finding(
        key="tiny",
        urgency=0.0,
        importance=0.0,
        actionable=False,
        category=Category.COMFORT,
    )
    engine.admit(finding, NOW)
    assert finding.tier is DeliveryTier.DISCARD
    assert visible_open_findings(store, NOW) == []
