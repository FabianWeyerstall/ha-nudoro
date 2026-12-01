"""In-memory store of findings, with persistence-friendly serialization."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from datetime import datetime, timedelta
from typing import Any, Final

from .lifecycle import transition
from .models import (
    Category,
    DeliveryTier,
    FeedbackKind,
    Finding,
    FindingStatus,
    ProposedAction,
    Severity,
)

STORAGE_VERSION: Final = 1
DEFAULT_RETENTION: Final = timedelta(days=30)
DEFAULT_MAX_FINDINGS: Final = 2000


class FindingStore:
    """Keep findings: at most one open finding per key, closed ones for review."""

    def __init__(self) -> None:
        """Create an empty store."""
        self._findings: list[Finding] = []
        self._open: dict[str, Finding] = {}

    def __iter__(self) -> Iterator[Finding]:
        """Iterate over all findings, oldest first."""
        return iter(self._findings)

    def __len__(self) -> int:
        """Return the number of stored findings."""
        return len(self._findings)

    def get_open(self, key: str) -> Finding | None:
        """Return the open finding for a key, if there is one."""
        return self._open.get(key)

    def open_findings(self) -> list[Finding]:
        """Return all open findings, oldest first."""
        return [finding for finding in self._findings if finding.is_open]

    def open_keys(self, detector: str | None = None) -> frozenset[str]:
        """Return the keys of open findings, optionally of one detector."""
        return frozenset(
            key
            for key, finding in self._open.items()
            if detector is None or finding.detector == detector
        )

    def add(self, finding: Finding) -> Finding:
        """Add a new finding, or return the open one with the same key."""
        existing = self._open.get(finding.key)
        if existing is not None:
            return existing
        self._findings.append(finding)
        if finding.is_open:
            self._open[finding.key] = finding
        return finding

    def close(self, key: str, now: datetime) -> Finding | None:
        """Close the open finding for a key because its condition cleared."""
        finding = self._open.pop(key, None)
        if finding is not None:
            transition(finding, FindingStatus.CLOSED, at=now)
        return finding

    def find(self, uid: str) -> Finding | None:
        """Return the finding with this unique ID, if it is stored."""
        for finding in reversed(self._findings):
            if finding.uid == uid:
                return finding
        return None

    def find_by_token(self, token: str) -> Finding | None:
        """Return the finding with this notification token, if any."""
        for finding in reversed(self._findings):
            if finding.token == token:
                return finding
        return None

    def _require(self, uid: str) -> Finding:
        if (finding := self.find(uid)) is None:
            raise KeyError(uid)
        return finding

    def set_feedback(
        self, uid: str, feedback: FeedbackKind | None, now: datetime
    ) -> Finding:
        """Record (or clear, with None) a person's verdict on a finding."""
        finding = self._require(uid)
        finding.feedback = feedback
        finding.feedback_at = None if feedback is None else now
        return finding

    def acknowledge(self, uid: str, now: datetime) -> Finding:
        """Hide a finding until its situation ends. It is not reported again."""
        finding = self._require(uid)
        finding.acknowledged_at = now
        finding.snoozed_until = None
        return finding

    def snooze(self, uid: str, until: datetime) -> Finding:
        """Hide a finding until ``until``."""
        finding = self._require(uid)
        finding.snoozed_until = until
        return finding

    def restore(self, uid: str) -> Finding:
        """Show an acknowledged or snoozed finding again."""
        finding = self._require(uid)
        finding.acknowledged_at = None
        finding.snoozed_until = None
        return finding

    def feedback_counts(
        self, *, key: str | None = None, detector: str | None = None
    ) -> tuple[int, int]:
        """Count (helpful, annoying) ratings of stored findings.

        Filter by situation ``key`` or by ``detector``; ratings stay as long
        as the findings are kept (30 days by default).
        """
        helpful = annoying = 0
        for finding in self._findings:
            if key is not None and finding.key != key:
                continue
            if detector is not None and finding.detector != detector:
                continue
            if finding.feedback is FeedbackKind.HELPFUL:
                helpful += 1
            elif finding.feedback is FeedbackKind.ANNOYING:
                annoying += 1
        return helpful, annoying

    def reports_since(self, key: str, since: datetime) -> int:
        """Count findings with this key detected at or after ``since``."""
        return sum(
            1
            for finding in self._findings
            if finding.key == key and finding.detected_at >= since
        )

    def prune(
        self,
        now: datetime,
        retention: timedelta = DEFAULT_RETENTION,
        max_findings: int = DEFAULT_MAX_FINDINGS,
    ) -> int:
        """Drop closed findings past retention and cap the total. Return count."""
        cutoff = now - retention
        before = len(self._findings)
        kept = [
            finding
            for finding in self._findings
            if finding.is_open
            or (closed_at := finding.closed_at) is None
            or closed_at >= cutoff
        ]
        if len(kept) > max_findings:
            open_ones = [finding for finding in kept if finding.is_open]
            closed = [finding for finding in kept if not finding.is_open]
            room = max(max_findings - len(open_ones), 0)
            keep_closed = closed[-room:] if room else []
            kept = sorted(open_ones + keep_closed, key=lambda f: f.detected_at)
        self._findings = kept
        return before - len(kept)

    def to_dict(self) -> dict[str, Any]:
        """Serialize all findings for storage."""
        return {"findings": [finding_to_dict(f) for f in self._findings]}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> FindingStore:
        """Restore a store from ``to_dict`` output. Broken entries are skipped."""
        store = cls()
        for raw in data.get("findings", []):
            try:
                finding = finding_from_dict(raw)
            except (KeyError, TypeError, ValueError):
                continue
            store._findings.append(finding)
            if finding.is_open:
                store._open[finding.key] = finding
        return store


def finding_to_dict(finding: Finding) -> dict[str, Any]:
    """Serialize a finding to JSON-compatible data."""
    action = finding.proposed_action
    return {
        "key": finding.key,
        "detector": finding.detector,
        "category": finding.category.value,
        "reason": finding.reason,
        "reason_key": finding.reason_key,
        "reason_data": dict(finding.reason_data),
        "severity": finding.severity.value,
        "urgency": finding.urgency,
        "importance": finding.importance,
        "actionable": finding.actionable,
        "areas": list(finding.areas),
        "entity_ids": list(finding.entity_ids),
        "proposed_action": None
        if action is None
        else {
            "domain": action.domain,
            "service": action.service,
            "entity_id": action.entity_id,
            "data": dict(action.data),
        },
        "status": finding.status.value,
        "score": finding.score,
        "tier": None if finding.tier is None else finding.tier.value,
        "shadow": finding.shadow,
        "feedback": None if finding.feedback is None else finding.feedback.value,
        "feedback_at": _iso(finding.feedback_at),
        "acknowledged_at": _iso(finding.acknowledged_at),
        "snoozed_until": _iso(finding.snoozed_until),
        "delivered_to": list(finding.delivered_to),
        "delivered_at": _iso(finding.delivered_at),
        "digested_to": list(finding.digested_to),
        "repeats": finding.repeats,
        "feedback_factor": finding.feedback_factor,
        "detected_at": finding.detected_at.isoformat(),
        "history": [[at.isoformat(), status.value] for at, status in finding.history],
    }


def finding_from_dict(data: Mapping[str, Any]) -> Finding:
    """Restore a finding from ``finding_to_dict`` output."""
    action = data.get("proposed_action")
    tier = data.get("tier")
    feedback = data.get("feedback")
    return Finding(
        key=data["key"],
        detector=data["detector"],
        category=Category(data["category"]),
        reason=data["reason"],
        reason_key=data.get("reason_key", ""),
        reason_data=dict(data.get("reason_data", {})),
        severity=Severity(data.get("severity", Severity.NORMAL)),
        urgency=float(data.get("urgency", 0.0)),
        importance=float(data.get("importance", 0.5)),
        actionable=bool(data.get("actionable", True)),
        areas=tuple(data.get("areas", ())),
        entity_ids=tuple(data.get("entity_ids", ())),
        proposed_action=None
        if action is None
        else ProposedAction(
            domain=action["domain"],
            service=action["service"],
            entity_id=action["entity_id"],
            data=dict(action.get("data", {})),
        ),
        status=FindingStatus(data["status"]),
        score=data.get("score"),
        tier=None if tier is None else DeliveryTier(tier),
        shadow=bool(data.get("shadow", False)),
        feedback=None if feedback is None else FeedbackKind(feedback),
        feedback_at=_parse(data.get("feedback_at")),
        acknowledged_at=_parse(data.get("acknowledged_at")),
        snoozed_until=_parse(data.get("snoozed_until")),
        delivered_to=tuple(data.get("delivered_to", ())),
        delivered_at=_parse(data.get("delivered_at")),
        digested_to=tuple(data.get("digested_to", ())),
        repeats=int(data.get("repeats", 0)),
        feedback_factor=float(data.get("feedback_factor", 1.0)),
        detected_at=datetime.fromisoformat(data["detected_at"]),
        history=[
            (datetime.fromisoformat(at), FindingStatus(status))
            for at, status in data.get("history", [])
        ],
    )


def _iso(value: datetime | None) -> str | None:
    return None if value is None else value.isoformat()


def _parse(value: Any) -> datetime | None:
    return None if value is None else datetime.fromisoformat(value)
