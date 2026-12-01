"""Data model: a finding is the unit everything else in Nudoro hangs on."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
import hashlib
from typing import Any


class Category(StrEnum):
    """What a finding is about. People get categories unlocked one by one."""

    SECURITY = "security"
    WEATHER_BUILDING = "weather_building"
    ENERGY = "energy"
    HOUSEHOLD = "household"
    DEVICE_HEALTH = "device_health"
    COMFORT = "comfort"


class Severity(StrEnum):
    """How dangerous the situation behind a finding is."""

    NORMAL = "normal"
    CRITICAL = "critical"


class FindingStatus(StrEnum):
    """Lifecycle states. Allowed moves between them live in ``lifecycle``."""

    DETECTED = "detected"
    SCORED = "scored"
    DISCARDED = "discarded"
    COLLECTED = "collected"
    DELIVERED = "delivered"
    ANSWERED = "answered"
    IGNORED = "ignored"
    CLOSED = "closed"


class DeliveryTier(StrEnum):
    """How a finding reaches people, decided by its score."""

    IMMEDIATE = "immediate"
    NEXT_MOMENT = "next_moment"
    DIGEST = "digest"
    PULL_ONLY = "pull_only"
    DISCARD = "discard"


class FeedbackKind(StrEnum):
    """What a person can answer to a delivered finding."""

    HELPFUL = "helpful"
    ANNOYING = "annoying"
    LATER = "later"
    ACTION_CONFIRMED = "action_confirmed"


def utcnow() -> datetime:
    """Return the current time in UTC."""
    return datetime.now(UTC)


@dataclass(frozen=True)
class ProposedAction:
    """An action Nudoro may suggest. It never runs without passing the policy."""

    domain: str
    service: str
    entity_id: str
    data: Mapping[str, Any] = field(default_factory=dict, hash=False)


@dataclass
class Finding:
    """Something a detector noticed that may be worth telling someone.

    ``urgency`` and ``importance`` range from 0.0 to 1.0. ``key`` identifies
    the situation, so the same situation is never reported twice in parallel.
    ``reason`` is a plain English explanation for logs and diagnostics;
    ``reason_key`` and ``reason_data`` let the formatter build localized text.
    """

    key: str
    detector: str
    category: Category
    reason: str
    severity: Severity = Severity.NORMAL
    urgency: float = 0.0
    importance: float = 0.5
    actionable: bool = True
    areas: tuple[str, ...] = ()
    entity_ids: tuple[str, ...] = ()
    proposed_action: ProposedAction | None = None
    reason_key: str = ""
    reason_data: Mapping[str, Any] = field(default_factory=dict)
    status: FindingStatus = FindingStatus.DETECTED
    score: float | None = None
    tier: DeliveryTier | None = None
    # True when the finding was only recorded because shadow mode was on.
    shadow: bool = False
    # A person's verdict: was this worth telling? Also set in shadow mode,
    # where it rates what Nudoro would have said.
    feedback: FeedbackKind | None = None
    feedback_at: datetime | None = None
    # "Got it": hidden until the situation ends, never reported again for it.
    acknowledged_at: datetime | None = None
    # "Later": hidden until this time.
    snoozed_until: datetime | None = None
    # Recipients who got the finding as a push, and when the first one did.
    delivered_to: tuple[str, ...] = ()
    delivered_at: datetime | None = None
    # Recipients who got the finding in a daily brief.
    digested_to: tuple[str, ...] = ()
    # What the score was built from besides the finding itself: how often the
    # same situation came up in the last day and how ratings scaled it.
    repeats: int = 0
    feedback_factor: float = 1.0
    detected_at: datetime = field(default_factory=utcnow)
    history: list[tuple[datetime, FindingStatus]] = field(default_factory=list)

    def __post_init__(self) -> None:
        """Validate ranges and required text."""
        if not self.key:
            raise ValueError("A finding needs a non-empty key")
        if not self.reason:
            raise ValueError("A finding needs a reason: no reason, no hint")
        for name in ("urgency", "importance"):
            value = getattr(self, name)
            if not 0.0 <= value <= 1.0:
                raise ValueError(f"{name} must be between 0.0 and 1.0, got {value}")
        if not self.history:
            self.history.append((self.detected_at, self.status))

    @property
    def uid(self) -> str:
        """Return an ID unique across all findings, also for repeats of a key."""
        return f"{self.key}@{self.detected_at.isoformat()}"

    @property
    def token(self) -> str:
        """Return a short, stable ID for notification buttons and tags."""
        return hashlib.sha1(self.uid.encode(), usedforsecurity=False).hexdigest()[:12]

    def is_hidden(self, now: datetime) -> bool:
        """Return whether a person put the finding aside for now."""
        if self.acknowledged_at is not None:
            return True
        return self.snoozed_until is not None and self.snoozed_until > now

    @property
    def is_open(self) -> bool:
        """Return whether the situation behind the finding still exists."""
        return self.status is not FindingStatus.CLOSED

    @property
    def closed_at(self) -> datetime | None:
        """Return when the finding was closed, if it was."""
        for at, status in reversed(self.history):
            if status is FindingStatus.CLOSED:
                return at
        return None
