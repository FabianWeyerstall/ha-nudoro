"""Scoring: how much a finding deserves someone's attention, from 0.0 to 1.0.

Version 1 uses fixed weights. Learning from feedback enters only through
``ScoringContext.feedback_factor``, which later versions will compute.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Final

from .models import Category, DeliveryTier, Finding, Severity

__all__ = [
    "DEFAULT_THRESHOLDS",
    "DEFAULT_WEIGHTS",
    "DeliveryTier",
    "ScoringContext",
    "ScoringWeights",
    "TierThresholds",
    "explain_score",
    "feedback_factor",
    "repeat_factor",
    "score_finding",
    "tier_for",
]

DEFAULT_CATEGORY_WEIGHTS: Final[Mapping[Category, float]] = MappingProxyType(
    {
        Category.SECURITY: 1.0,
        Category.WEATHER_BUILDING: 0.8,
        Category.ENERGY: 0.6,
        Category.DEVICE_HEALTH: 0.6,
        Category.HOUSEHOLD: 0.5,
        Category.COMFORT: 0.3,
    }
)


@dataclass(frozen=True)
class ScoringWeights:
    """Weights of the score parts. They sum to 1.0, so the base stays in range."""

    urgency: float = 0.35
    importance: float = 0.25
    category: float = 0.20
    actionable: float = 0.20
    category_weights: Mapping[Category, float] = field(
        default_factory=lambda: DEFAULT_CATEGORY_WEIGHTS, hash=False
    )
    # Critical findings never score below this, whatever the feedback says.
    critical_floor: float = 0.80

    def __post_init__(self) -> None:
        """Check that the parts sum to 1.0."""
        total = self.urgency + self.importance + self.category + self.actionable
        if abs(total - 1.0) > 1e-9:
            raise ValueError(f"Scoring weights must sum to 1.0, got {total}")


@dataclass(frozen=True)
class ScoringContext:
    """Facts about the situation that are not part of the finding itself."""

    # How often this situation was reported recently. Repeats score lower.
    times_reported_recently: int = 0
    # Learned from feedback: below 1.0 dampens, above 1.0 boosts. Range 0..2.
    feedback_factor: float = 1.0

    def __post_init__(self) -> None:
        """Validate ranges."""
        if self.times_reported_recently < 0:
            raise ValueError("times_reported_recently cannot be negative")
        if not 0.0 <= self.feedback_factor <= 2.0:
            raise ValueError("feedback_factor must be between 0.0 and 2.0")


@dataclass(frozen=True)
class TierThresholds:
    """Lowest score for each delivery tier. Below ``pull_only`` is discarded."""

    immediate: float = 0.75
    next_moment: float = 0.55
    digest: float = 0.35
    pull_only: float = 0.15

    def __post_init__(self) -> None:
        """Thresholds must fall strictly from immediate to pull_only."""
        if (
            not (
                1.0 >= self.immediate > self.next_moment > self.digest > self.pull_only
            )
            or self.pull_only < 0.0
        ):
            raise ValueError("Tier thresholds must fall strictly within 0..1")


DEFAULT_WEIGHTS: Final = ScoringWeights()
DEFAULT_CONTEXT: Final = ScoringContext()
DEFAULT_THRESHOLDS: Final = TierThresholds()


def repeat_factor(times_reported_recently: int) -> float:
    """Return how much a repeat within a day lowers the score.

    Each repeat costs 15 %, down to half at most: a door left open twice a
    day still gets through, a window that keeps nagging slips to the brief.
    """
    return max(0.5, 1.0 - 0.15 * times_reported_recently)


def score_finding(
    finding: Finding,
    context: ScoringContext = DEFAULT_CONTEXT,
    weights: ScoringWeights = DEFAULT_WEIGHTS,
) -> float:
    """Return the attention score of a finding, between 0.0 and 1.0."""
    base = (
        weights.urgency * finding.urgency
        + weights.importance * finding.importance
        + weights.category * weights.category_weights.get(finding.category, 0.5)
        + weights.actionable * (1.0 if finding.actionable else 0.0)
    )
    novelty = repeat_factor(context.times_reported_recently)
    score = base * novelty * context.feedback_factor
    if finding.severity is Severity.CRITICAL:
        score = max(score, weights.critical_floor)
    return min(max(score, 0.0), 1.0)


def explain_score(
    finding: Finding, weights: ScoringWeights = DEFAULT_WEIGHTS
) -> dict[str, Any]:
    """Return how a finding's score came about, for people to read.

    The four parts are points out of 100 that add up to the base score; the
    factors then scale it, and a critical finding never drops below its floor.
    """
    parts = {
        "urgency": round(100 * weights.urgency * finding.urgency, 1),
        "importance": round(100 * weights.importance * finding.importance, 1),
        "category": round(
            100
            * weights.category
            * weights.category_weights.get(finding.category, 0.5),
            1,
        ),
        "actionable": round(
            100 * weights.actionable * (1.0 if finding.actionable else 0.0), 1
        ),
    }
    return {
        "parts": parts,
        "max": {
            "urgency": round(100 * weights.urgency, 1),
            "importance": round(100 * weights.importance, 1),
            "category": round(100 * weights.category, 1),
            "actionable": round(100 * weights.actionable, 1),
        },
        "base": round(sum(parts.values()), 1),
        "repeats": finding.repeats,
        "novelty": round(repeat_factor(finding.repeats), 2),
        "feedback": round(finding.feedback_factor, 2),
        "critical_floor": round(100 * weights.critical_floor)
        if finding.severity is Severity.CRITICAL
        else None,
        "score": None if finding.score is None else round(100 * finding.score),
    }


def feedback_factor(situation: tuple[int, int], detector: tuple[int, int]) -> float:
    """Return how much past ratings boost or dampen a new finding.

    Both arguments are (helpful, annoying) counts: of the same situation (for
    example this very window) and of the whole detector. The situation counts
    most. Two "annoying" for the same window halve its score; one "helpful"
    raises it by half. The result stays between 0.4 and 1.6, and critical
    findings keep their floor whatever the ratings say.
    """
    own = (2 + situation[0]) / (2 + situation[1])
    general = ((4 + detector[0]) / (4 + detector[1])) ** 0.5
    return min(max(own * general, 0.4), 1.6)


def tier_for(
    score: float, thresholds: TierThresholds = DEFAULT_THRESHOLDS
) -> DeliveryTier:
    """Map a score to its delivery tier."""
    if score >= thresholds.immediate:
        return DeliveryTier.IMMEDIATE
    if score >= thresholds.next_moment:
        return DeliveryTier.NEXT_MOMENT
    if score >= thresholds.digest:
        return DeliveryTier.DIGEST
    if score >= thresholds.pull_only:
        return DeliveryTier.PULL_ONLY
    return DeliveryTier.DISCARD
