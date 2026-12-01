"""Tests for scoring and delivery tiers."""

from __future__ import annotations

import pytest

from custom_components.nudoro.core.models import Category, Severity
from custom_components.nudoro.core.scoring import (
    DeliveryTier,
    ScoringContext,
    ScoringWeights,
    TierThresholds,
    score_finding,
    tier_for,
)

from .test_models import make_finding


def test_score_stays_in_range() -> None:
    """Even the most extreme finding scores at most 1.0."""
    finding = make_finding(urgency=1.0, importance=1.0, category=Category.SECURITY)
    assert score_finding(finding, ScoringContext(feedback_factor=2.0)) == 1.0


def test_more_urgent_scores_higher() -> None:
    """Urgency raises the score."""
    calm = make_finding(urgency=0.1)
    urgent = make_finding(urgency=0.9)
    assert score_finding(urgent) > score_finding(calm)


def test_security_outranks_comfort() -> None:
    """With everything else equal, the category decides."""
    security = make_finding(category=Category.SECURITY)
    comfort = make_finding(category=Category.COMFORT)
    assert score_finding(security) > score_finding(comfort)


def test_repeats_score_lower() -> None:
    """Each repeat within a day costs 15 %, down to half at most."""
    finding = make_finding(urgency=0.8)
    fresh = score_finding(finding)
    repeated = score_finding(finding, ScoringContext(times_reported_recently=2))
    assert repeated == pytest.approx(fresh * 0.7)
    many = score_finding(finding, ScoringContext(times_reported_recently=9))
    assert many == pytest.approx(fresh * 0.5)


def test_door_left_open_twice_still_pushes() -> None:
    """A door open too long a second time in a day stays a push."""
    door = make_finding(urgency=0.3, importance=0.7, category=Category.SECURITY)
    again = score_finding(door, ScoringContext(times_reported_recently=1))
    assert tier_for(again) is DeliveryTier.NEXT_MOMENT


def test_annoying_feedback_dampens() -> None:
    """A learned feedback factor below 1 lowers the score."""
    finding = make_finding(urgency=0.8)
    assert score_finding(finding, ScoringContext(feedback_factor=0.5)) < (
        score_finding(finding)
    )


def test_critical_findings_cannot_be_trained_away() -> None:
    """Critical findings keep the floor, even after repeated 'annoying'."""
    finding = make_finding(severity=Severity.CRITICAL, urgency=0.0, importance=0.0)
    context = ScoringContext(times_reported_recently=5, feedback_factor=0.0)
    score = score_finding(finding, context)
    assert score == ScoringWeights().critical_floor
    assert tier_for(score) is DeliveryTier.IMMEDIATE


@pytest.mark.parametrize(
    ("score", "tier"),
    [
        (1.0, DeliveryTier.IMMEDIATE),
        (0.75, DeliveryTier.IMMEDIATE),
        (0.7499, DeliveryTier.NEXT_MOMENT),
        (0.55, DeliveryTier.NEXT_MOMENT),
        (0.35, DeliveryTier.DIGEST),
        (0.15, DeliveryTier.PULL_ONLY),
        (0.1499, DeliveryTier.DISCARD),
        (0.0, DeliveryTier.DISCARD),
    ],
)
def test_tier_boundaries(score: float, tier: DeliveryTier) -> None:
    """Each threshold belongs to the higher tier."""
    assert tier_for(score) is tier


def test_weights_must_sum_to_one() -> None:
    """Weights that do not add up are refused."""
    with pytest.raises(ValueError, match=r"sum to 1\.0"):
        ScoringWeights(urgency=0.5)


def test_thresholds_must_fall() -> None:
    """Thresholds in the wrong order are refused."""
    with pytest.raises(ValueError):
        TierThresholds(immediate=0.5, next_moment=0.6)


@pytest.mark.parametrize("factor", [-0.1, 2.1])
def test_feedback_factor_range(factor: float) -> None:
    """The learned factor stays between 0 and 2."""
    with pytest.raises(ValueError):
        ScoringContext(feedback_factor=factor)


class TestFeedbackFactor:
    def test_neutral_and_direction(self) -> None:
        from custom_components.nudoro.core.scoring import (
            feedback_factor,
        )

        assert feedback_factor((0, 0), (0, 0)) == 1.0
        assert feedback_factor((0, 2), (0, 2)) < 0.5
        assert feedback_factor((1, 0), (1, 0)) > 1.5
        assert feedback_factor((0, 20), (0, 50)) == 0.4
        assert feedback_factor((20, 0), (50, 0)) == 1.6


class TestExplainScore:
    def test_parts_add_up(self) -> None:
        from custom_components.nudoro.core.models import (
            Category,
            Finding,
            Severity,
        )
        from custom_components.nudoro.core.scoring import (
            explain_score,
            score_finding,
        )

        finding = Finding(
            key="k",
            detector="d",
            category=Category.SECURITY,
            reason="r",
            urgency=0.8,
            importance=0.6,
            actionable=True,
        )
        finding.score = score_finding(finding)
        explanation = explain_score(finding)
        assert explanation["base"] == pytest.approx(
            sum(explanation["parts"].values()), abs=0.2
        )
        assert explanation["score"] == round(100 * finding.score)
        assert explanation["max"]["urgency"] == 35
        assert explanation["critical_floor"] is None
        finding.severity = Severity.CRITICAL
        assert explain_score(finding)["critical_floor"] == 80
