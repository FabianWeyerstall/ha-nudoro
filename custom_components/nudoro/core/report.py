"""Summaries of the store for sensors, diagnostics and the shadow log."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta
from typing import Any, Final

from .models import Finding, FindingStatus
from .store import FindingStore

SHADOW_PERIOD: Final = timedelta(days=7)
MAX_ENTRIES: Final = 20


def finding_summary(finding: Finding) -> dict[str, Any]:
    """Return the compact, JSON-friendly view of a finding."""
    closed_at = finding.closed_at
    return {
        "key": finding.key,
        "detector": finding.detector,
        "category": finding.category.value,
        "severity": finding.severity.value,
        "reason": finding.reason,
        "score": None if finding.score is None else round(finding.score, 2),
        "tier": None if finding.tier is None else finding.tier.value,
        "status": finding.status.value,
        "shadow": finding.shadow,
        "detected_at": finding.detected_at.isoformat(),
        "closed_at": None if closed_at is None else closed_at.isoformat(),
    }


def visible_open_findings(store: FindingStore) -> list[Finding]:
    """Open findings worth showing: everything except silent discards.

    Shadow findings count, because shadow mode exists to show what Nudoro
    would have reported.
    """
    return [
        finding
        for finding in store.open_findings()
        if finding.shadow or finding.status is not FindingStatus.DISCARDED
    ]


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
