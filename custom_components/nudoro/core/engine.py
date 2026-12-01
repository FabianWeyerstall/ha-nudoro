"""The engine: run detectors, admit new findings, close cleared ones."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import logging
from typing import Final

from .detectors.base import Detector
from .lifecycle import transition
from .models import DeliveryTier, Finding, FindingStatus
from .scoring import (
    DEFAULT_THRESHOLDS,
    DEFAULT_WEIGHTS,
    ScoringContext,
    ScoringWeights,
    TierThresholds,
    feedback_factor,
    score_finding,
    tier_for,
)
from .snapshot import HouseSnapshot
from .store import FindingStore

_LOGGER = logging.getLogger(__name__)

# Repeats of the same situation within this window score lower.
NOVELTY_WINDOW: Final = timedelta(hours=24)


@dataclass
class RunResult:
    """What changed in one engine run."""

    new: list[Finding] = field(default_factory=list)
    closed: list[Finding] = field(default_factory=list)
    failed_detectors: list[str] = field(default_factory=list)

    @property
    def changed(self) -> bool:
        """Return whether anything changed."""
        return bool(self.new or self.closed)


class Engine:
    """Decide what happens to each candidate a detector reports."""

    def __init__(
        self,
        store: FindingStore,
        *,
        shadow_mode: bool = True,
        weights: ScoringWeights = DEFAULT_WEIGHTS,
        thresholds: TierThresholds = DEFAULT_THRESHOLDS,
        novelty_window: timedelta = NOVELTY_WINDOW,
    ) -> None:
        """Create an engine working on ``store``."""
        self.store = store
        self.shadow_mode = shadow_mode
        self._weights = weights
        self._thresholds = thresholds
        self._novelty_window = novelty_window

    def run(
        self,
        snapshot: HouseSnapshot,
        detectors: Iterable[Detector],
        *,
        hold: frozenset[str] = frozenset(),
    ) -> RunResult:
        """Evaluate all detectors against the snapshot.

        Findings of detectors that are not in ``detectors`` (for example
        because the user switched them off) are closed.

        A finding is not closed while one of its entities is unavailable or
        unknown: missing data is no evidence that the situation is over. The
        findings of detectors in ``hold`` are not closed at all, for example
        while normal values are still being read after a start. This keeps
        restarts from closing and reopening findings.
        """
        result = RunResult()
        active_ids: set[str] = set()
        for detector in detectors:
            active_ids.add(detector.id)
            open_keys = self.store.open_keys(detector.id)
            try:
                candidates = detector.evaluate(snapshot, open_keys)
            except Exception:
                # One broken detector must not silence the others. Its open
                # findings stay open until it works again.
                _LOGGER.exception("Detector %s failed", detector.id)
                result.failed_detectors.append(detector.id)
                continue
            seen: set[str] = set()
            for candidate in candidates:
                if candidate.key in seen:
                    continue
                seen.add(candidate.key)
                if candidate.key not in open_keys:
                    result.new.append(self.admit(candidate, snapshot.now))
            if detector.id in hold:
                continue
            for key in open_keys - seen:
                finding = self.store.get_open(key)
                if finding is not None and _lacks_data(finding, snapshot):
                    continue
                if (closed := self.store.close(key, snapshot.now)) is not None:
                    result.closed.append(closed)
        orphaned = [
            key
            for key in self.store.open_keys()
            if (finding := self.store.get_open(key)) is not None
            and finding.detector not in active_ids
        ]
        for key in orphaned:
            if (closed := self.store.close(key, snapshot.now)) is not None:
                result.closed.append(closed)
        return result

    def admit(self, candidate: Finding, now: datetime) -> Finding:
        """Store, score and route a new finding."""
        previous = self.store.reports_since(candidate.key, now - self._novelty_window)
        finding = self.store.add(candidate)
        if finding is not candidate:
            return finding
        context = ScoringContext(
            times_reported_recently=previous,
            feedback_factor=feedback_factor(
                self.store.feedback_counts(key=finding.key),
                self.store.feedback_counts(detector=finding.detector),
            ),
        )
        finding.repeats = context.times_reported_recently
        finding.feedback_factor = context.feedback_factor
        finding.score = score_finding(finding, context, self._weights)
        finding.tier = tier_for(finding.score, self._thresholds)
        transition(finding, FindingStatus.SCORED, at=now)
        if self.shadow_mode:
            finding.shadow = True
            transition(finding, FindingStatus.DISCARDED, at=now)
        elif finding.tier is DeliveryTier.DISCARD:
            transition(finding, FindingStatus.DISCARDED, at=now)
        elif finding.tier is DeliveryTier.DIGEST:
            transition(finding, FindingStatus.COLLECTED, at=now)
        # IMMEDIATE, NEXT_MOMENT and PULL_ONLY stay SCORED until delivery
        # exists (step 3) or someone asks for open findings.
        return finding


_NO_DATA = frozenset({"unavailable", "unknown"})


def _lacks_data(finding: Finding, snapshot: HouseSnapshot) -> bool:
    """Return whether an entity of the finding currently has no state."""
    for entity_id in finding.entity_ids:
        entity = snapshot.get(entity_id)
        if entity is not None and entity.state in _NO_DATA:
            return True
    return False
