"""Delivery: who gets which finding, now or in the daily brief.

The rules, from the concept:

- A recipient only gets categories unlocked for them. Admins get everything.
- "Immediate" findings go out right away. "Next moment" findings wait until
  the recipient is at home, if a person is linked to them.
- Quiet hours hold back everything except critical findings. What is still
  open when the quiet hours end goes out then.
- Each recipient has a daily budget of interruptions. Above it, findings
  move to the daily brief. Critical findings ignore the budget.
- "Digest" findings, and everything that did not fit the budget, go into
  one daily brief at a set time.
- Nothing is ever delivered in shadow mode, and hidden findings (acknowledged
  or snoozed) are not delivered either.

Delivery is level-based: every evaluation asks again what is still owed to
whom. That way a restart, a quiet period or a snooze never loses a finding.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, time
from typing import Final

from .models import Category, DeliveryTier, Finding, Severity

DEFAULT_QUIET_START: Final = time(22, 0)
DEFAULT_QUIET_END: Final = time(7, 0)
DEFAULT_DIGEST_TIME: Final = time(19, 0)
DEFAULT_DAILY_BUDGET: Final = 5

_PUSH_TIERS: Final = frozenset({DeliveryTier.IMMEDIATE, DeliveryTier.NEXT_MOMENT})
_DIGEST_TIERS: Final = frozenset(
    {DeliveryTier.IMMEDIATE, DeliveryTier.NEXT_MOMENT, DeliveryTier.DIGEST}
)


@dataclass(frozen=True)
class Recipient:
    """Someone who gets findings, on one notification service."""

    id: str
    name: str
    notify_service: str
    admin: bool = False
    categories: frozenset[Category] = field(default_factory=frozenset)
    # Person entity whose presence decides "next moment" delivery.
    person_entity: str | None = None

    def receives(self, category: Category) -> bool:
        """Return whether this recipient gets findings of ``category``."""
        return self.admin or category in self.categories


@dataclass(frozen=True)
class DeliveryRules:
    """Settings that apply to all recipients."""

    quiet_start: time = DEFAULT_QUIET_START
    quiet_end: time = DEFAULT_QUIET_END
    digest_time: time = DEFAULT_DIGEST_TIME
    daily_budget: int = DEFAULT_DAILY_BUDGET

    def is_quiet(self, local: time) -> bool:
        """Return whether ``local`` falls into the quiet hours.

        Equal start and end mean there are no quiet hours.
        """
        start, end = self.quiet_start, self.quiet_end
        if start == end:
            return False
        if start < end:
            return start <= local < end
        return local >= start or local < end


@dataclass
class Push:
    """One finding to push to one recipient now."""

    recipient: Recipient
    finding: Finding


def _deliverable(finding: Finding, now: datetime) -> bool:
    return (
        finding.is_open
        and not finding.shadow
        and finding.tier is not None
        and not finding.is_hidden(now)
    )


def due_pushes(
    findings: Iterable[Finding],
    recipients: Iterable[Recipient],
    rules: DeliveryRules,
    *,
    now: datetime,
    local_now: datetime,
    home: Mapping[str, bool],
    sent_today: Mapping[str, int],
) -> list[Push]:
    """Return the pushes that are owed right now.

    ``home`` tells for each person entity whether they are at home.
    ``sent_today`` counts the pushes each recipient got today; findings over
    the budget are left for the daily brief.
    """
    quiet = rules.is_quiet(local_now.time())
    budget_used = dict(sent_today)
    pushes: list[Push] = []
    ordered = sorted(
        (finding for finding in findings if _deliverable(finding, now)),
        key=lambda finding: finding.score or 0.0,
        reverse=True,
    )
    for finding in ordered:
        critical = finding.severity is Severity.CRITICAL
        if finding.tier not in _PUSH_TIERS and not critical:
            continue
        if quiet and not critical:
            continue
        for recipient in recipients:
            if recipient.id in finding.delivered_to:
                continue
            if not recipient.receives(finding.category) and not (
                critical and recipient.admin
            ):
                continue
            if (
                finding.tier is DeliveryTier.NEXT_MOMENT
                and not critical
                and recipient.person_entity is not None
                and not home.get(recipient.person_entity, True)
            ):
                continue
            if not critical:
                if budget_used.get(recipient.id, 0) >= rules.daily_budget:
                    continue
                budget_used[recipient.id] = budget_used.get(recipient.id, 0) + 1
            pushes.append(Push(recipient=recipient, finding=finding))
    return pushes


def digest_for(
    findings: Iterable[Finding], recipient: Recipient, *, now: datetime
) -> list[Finding]:
    """Return what goes into a recipient's daily brief, most important first.

    That is every open finding of their categories that they have not been
    pushed and have not had in an earlier brief, from the immediate, next
    moment and digest tiers.
    """
    chosen = [
        finding
        for finding in findings
        if _deliverable(finding, now)
        and finding.tier in _DIGEST_TIERS
        and recipient.receives(finding.category)
        and recipient.id not in finding.delivered_to
        and recipient.id not in finding.digested_to
    ]
    chosen.sort(key=lambda finding: finding.score or 0.0, reverse=True)
    return chosen
