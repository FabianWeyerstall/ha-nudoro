"""Summaries of the store for sensors, diagnostics and the shadow log."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta
from typing import Any, Final

from .models import DeliveryTier, FeedbackKind, Finding, FindingStatus
from .scoring import explain_score
from .store import FindingStore

SHADOW_PERIOD: Final = timedelta(days=7)
MAX_ENTRIES: Final = 20


def _iso(value: datetime | None) -> str | None:
    return None if value is None else value.isoformat()


def finding_summary(finding: Finding) -> dict[str, Any]:
    """Return the compact, JSON-friendly view of a finding."""
    return {
        "uid": finding.uid,
        "key": finding.key,
        "detector": finding.detector,
        "category": finding.category.value,
        "severity": finding.severity.value,
        "reason": finding.reason,
        "score": None if finding.score is None else round(finding.score, 2),
        "tier": None if finding.tier is None else finding.tier.value,
        "status": finding.status.value,
        "shadow": finding.shadow,
        "feedback": None if finding.feedback is None else finding.feedback.value,
        "acknowledged_at": _iso(finding.acknowledged_at),
        "snoozed_until": _iso(finding.snoozed_until),
        "delivered": bool(finding.delivered_to),
        "in_digest": bool(finding.digested_to),
        "detected_at": finding.detected_at.isoformat(),
        "closed_at": _iso(finding.closed_at),
    }


def finding_details(finding: Finding) -> dict[str, Any]:
    """Return everything the panel needs to show and localize a finding."""
    return {
        **finding_summary(finding),
        "reason_key": finding.reason_key,
        "reason_data": dict(finding.reason_data),
        "areas": list(finding.areas),
        "entity_ids": list(finding.entity_ids),
        "explanation": explain_score(finding),
    }


def visible_open_findings(store: FindingStore, now: datetime) -> list[Finding]:
    """Open findings worth showing, most important first.

    Discards (too unimportant even for the panel) and findings a person put
    aside (acknowledged, or snoozed until later) are left out. Shadow
    findings count, because shadow mode exists to show what Nudoro would
    have reported.
    """
    visible = [
        finding
        for finding in store.open_findings()
        if (finding.shadow or finding.status is not FindingStatus.DISCARDED)
        and finding.tier is not DeliveryTier.DISCARD
        and not finding.is_hidden(now)
    ]
    return sorted(visible, key=lambda f: f.score or 0.0, reverse=True)


def recent_findings(
    store: FindingStore, now: datetime, *, period: timedelta = SHADOW_PERIOD
) -> list[Finding]:
    """Return findings detected within the period, newest first."""
    since = now - period
    recent = [f for f in store if f.detected_at >= since]
    return sorted(recent, key=lambda f: f.detected_at, reverse=True)


def detector_stats(
    store: FindingStore, now: datetime, *, period: timedelta = SHADOW_PERIOD
) -> dict[str, dict[str, int]]:
    """Count findings and verdicts per detector within the period."""
    stats: dict[str, dict[str, int]] = {}
    for finding in recent_findings(store, now, period=period):
        entry = stats.setdefault(
            finding.detector,
            {"total": 0, "open": 0, "helpful": 0, "annoying": 0, "unrated": 0},
        )
        entry["total"] += 1
        entry["open"] += int(finding.is_open)
        if finding.feedback is FeedbackKind.HELPFUL:
            entry["helpful"] += 1
        elif finding.feedback is FeedbackKind.ANNOYING:
            entry["annoying"] += 1
        else:
            entry["unrated"] += 1
    return stats


def shadow_summary(
    store: FindingStore,
    now: datetime,
    *,
    period: timedelta = SHADOW_PERIOD,
    max_entries: int = MAX_ENTRIES,
) -> dict[str, Any]:
    """Summarize what Nudoro would have reported within ``period``."""
    since = now - period
    entries = [f for f in store if f.shadow and f.detected_at >= since]
    by_tier = Counter(f.tier.value for f in entries if f.tier is not None)
    by_detector = Counter(f.detector for f in entries)
    latest = sorted(entries, key=lambda f: f.detected_at, reverse=True)
    return {
        "count": len(entries),
        "period_days": period.days,
        "by_tier": dict(by_tier),
        "by_detector": dict(by_detector),
        "entries": [finding_summary(f) for f in latest[:max_entries]],
    }
