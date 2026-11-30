"""Tests for the finding lifecycle."""

from __future__ import annotations

import pytest

from custom_components.nudoro.core.lifecycle import (
    ALLOWED_TRANSITIONS,
    InvalidTransitionError,
    can_transition,
    transition,
)
from custom_components.nudoro.core.models import FindingStatus

from .test_models import make_finding

S = FindingStatus


def test_every_status_has_rules() -> None:
    """No status is missing from the transition table."""
    assert set(ALLOWED_TRANSITIONS) == set(FindingStatus)


def test_happy_path_to_closed() -> None:
    """Detected, scored, delivered, answered, closed: all recorded in order."""
    finding = make_finding()
    for status in (S.SCORED, S.DELIVERED, S.ANSWERED, S.CLOSED):
        transition(finding, status)
    assert [status for _, status in finding.history] == [
        S.DETECTED,
        S.SCORED,
        S.DELIVERED,
        S.ANSWERED,
        S.CLOSED,
    ]


def test_later_sends_finding_back_to_digest() -> None:
    """An answer of "later" puts the finding into the next digest."""
    finding = make_finding()
    for status in (S.SCORED, S.DELIVERED, S.ANSWERED, S.COLLECTED, S.DELIVERED):
        transition(finding, status)
    assert finding.status is S.DELIVERED


@pytest.mark.parametrize("status", [s for s in FindingStatus if s is not S.CLOSED])
def test_any_open_status_can_close(status: FindingStatus) -> None:
    """The condition behind a finding can clear at any time."""
    assert can_transition(status, S.CLOSED)


def test_closed_is_final() -> None:
    """Nothing follows a closed finding."""
    finding = make_finding()
    transition(finding, S.CLOSED)
    with pytest.raises(InvalidTransitionError):
        transition(finding, S.SCORED)


@pytest.mark.parametrize(
    ("current", "new"),
    [
        (S.DETECTED, S.DELIVERED),  # must be scored first
        (S.DISCARDED, S.DELIVERED),  # discarded findings stay silent
        (S.IGNORED, S.COLLECTED),
    ],
)
def test_forbidden_transitions(current: FindingStatus, new: FindingStatus) -> None:
    """Skipping the scoring step or reviving a dropped finding is refused."""
    assert not can_transition(current, new)
