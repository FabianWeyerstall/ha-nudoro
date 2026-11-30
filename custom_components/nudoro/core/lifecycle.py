"""Lifecycle of a finding: which status may follow which."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Final

from .models import Finding, FindingStatus, utcnow

_S = FindingStatus

# Every state except CLOSED may close directly, because the condition behind
# a finding can clear at any time (for example, the window gets shut).
ALLOWED_TRANSITIONS: Final[Mapping[FindingStatus, frozenset[FindingStatus]]] = {
    _S.DETECTED: frozenset({_S.SCORED, _S.CLOSED}),
    _S.SCORED: frozenset({_S.DISCARDED, _S.COLLECTED, _S.DELIVERED, _S.CLOSED}),
    _S.DISCARDED: frozenset({_S.CLOSED}),
    _S.COLLECTED: frozenset({_S.DELIVERED, _S.CLOSED}),
    _S.DELIVERED: frozenset({_S.ANSWERED, _S.IGNORED, _S.CLOSED}),
    # "Later" sends an answered finding back to the next digest.
    _S.ANSWERED: frozenset({_S.COLLECTED, _S.CLOSED}),
    _S.IGNORED: frozenset({_S.CLOSED}),
    _S.CLOSED: frozenset(),
}


class InvalidTransitionError(Exception):
    """Raised when a finding is moved to a status that may not follow."""


def can_transition(current: FindingStatus, new: FindingStatus) -> bool:
    """Return whether ``new`` may follow ``current``."""
    return new in ALLOWED_TRANSITIONS[current]


def transition(
    finding: Finding, new: FindingStatus, *, at: datetime | None = None
) -> None:
    """Move a finding to a new status and record it in its history."""
    if not can_transition(finding.status, new):
        raise InvalidTransitionError(
            f"{finding.key}: {finding.status} cannot change to {new}"
        )
    finding.status = new
    finding.history.append((at or utcnow(), new))
