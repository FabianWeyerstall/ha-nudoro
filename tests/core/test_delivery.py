"""Tests for delivery rules and notification texts."""

from __future__ import annotations

from datetime import UTC, datetime, time, timedelta

import pytest

from custom_components.nudoro.core.delivery import (
    DeliveryRules,
    Recipient,
    digest_for,
    due_pushes,
)
from custom_components.nudoro.core.models import (
    Category,
    DeliveryTier,
    Finding,
    Severity,
)
from custom_components.nudoro.core.texts import finding_text, language_of, ui_text

NOW = datetime(2026, 12, 1, 15, 0, tzinfo=UTC)
DAY = datetime(2026, 12, 1, 15, 0)
NIGHT = datetime(2026, 12, 1, 23, 30)

ADMIN = Recipient(id="a", name="Fabian", notify_service="mobile_app_a", admin=True)
MEMBER = Recipient(
    id="m",
    name="Ina",
    notify_service="mobile_app_m",
    categories=frozenset({Category.SECURITY}),
    person_entity="person.ina",
)


def finding(
    key: str,
    *,
    tier: DeliveryTier = DeliveryTier.IMMEDIATE,
    category: Category = Category.WEATHER_BUILDING,
    severity: Severity = Severity.NORMAL,
    score: float = 0.8,
) -> Finding:
    """Build a scored finding."""
    item = Finding(
        key=key,
        detector="test",
        category=category,
        reason=f"{key} reason",
        severity=severity,
        detected_at=NOW - timedelta(minutes=5),
    )
    item.tier = tier
    item.score = score
    return item


def pushes(findings, *, local=DAY, rules=None, home=None, sent=None):
    """Return (recipient id, key) pairs that are due."""
    return [
        (push.recipient.id, push.finding.key)
        for push in due_pushes(
            findings,
            [ADMIN, MEMBER],
            rules or DeliveryRules(),
            now=NOW,
            local_now=local,
            home=home or {"person.ina": True},
            sent_today=sent or {},
        )
    ]


class TestRules:
    @pytest.mark.parametrize(
        ("local", "quiet"),
        [
            (time(21, 59), False),
            (time(22, 0), True),
            (time(3, 0), True),
            (time(7, 0), False),
        ],
    )
    def test_quiet_hours_over_midnight(self, local: time, quiet: bool) -> None:
        assert DeliveryRules().is_quiet(local) is quiet

    def test_quiet_hours_within_a_day_and_none(self) -> None:
        rules = DeliveryRules(quiet_start=time(13, 0), quiet_end=time(15, 0))
        assert rules.is_quiet(time(14, 0))
        assert not rules.is_quiet(time(16, 0))
        assert not DeliveryRules(quiet_start=time(0), quiet_end=time(0)).is_quiet(
            time(3)
        )


class TestPushes:
    def test_categories_decide_who_gets_what(self) -> None:
        rain = finding("rain")
        door = finding("door", category=Category.SECURITY)
        assert pushes([rain, door]) == [("a", "rain"), ("a", "door"), ("m", "door")]

    def test_digest_and_pull_tiers_are_not_pushed(self) -> None:
        assert pushes([finding("x", tier=DeliveryTier.DIGEST)]) == []
        assert pushes([finding("y", tier=DeliveryTier.PULL_ONLY)]) == []

    def test_shadow_hidden_closed_and_delivered_are_skipped(self) -> None:
        shadow = finding("shadow")
        shadow.shadow = True
        hidden = finding("hidden")
        hidden.snoozed_until = NOW + timedelta(hours=1)
        done = finding("done")
        done.delivered_to = ("a",)
        assert pushes([shadow, hidden, done]) == []

    def test_quiet_hours_hold_back_all_but_critical(self) -> None:
        normal = finding("rain")
        critical = finding(
            "leak", severity=Severity.CRITICAL, category=Category.SECURITY, score=1.0
        )
        assert pushes([normal, critical], local=NIGHT) == [
            ("a", "leak"),
            ("m", "leak"),
        ]

    def test_critical_reaches_admins_whatever_their_categories(self) -> None:
        member_only = Recipient(
            id="x", name="X", notify_service="s", categories=frozenset()
        )
        critical = finding("leak", severity=Severity.CRITICAL, tier=DeliveryTier.DIGEST)
        result = due_pushes(
            [critical],
            [ADMIN, member_only],
            DeliveryRules(),
            now=NOW,
            local_now=DAY,
            home={},
            sent_today={},
        )
        assert [push.recipient.id for push in result] == ["a"]

    def test_next_moment_waits_until_home(self) -> None:
        door = finding(
            "door", tier=DeliveryTier.NEXT_MOMENT, category=Category.SECURITY
        )
        assert pushes([door], home={"person.ina": False}) == [("a", "door")]
        assert pushes([door], home={"person.ina": True}) == [
            ("a", "door"),
            ("m", "door"),
        ]

    def test_budget(self) -> None:
        rules = DeliveryRules(daily_budget=2)
        items = [finding(f"f{i}", score=0.9 - i / 10) for i in range(3)]
        assert pushes(items, rules=rules) == [("a", "f0"), ("a", "f1")]
        assert pushes(items, rules=rules, sent={"a": 2}) == []
        critical = finding("leak", severity=Severity.CRITICAL)
        assert pushes([critical], rules=rules, sent={"a": 2}) == [("a", "leak")]


class TestDigest:
    def test_what_goes_into_the_brief(self) -> None:
        digest = finding("d", tier=DeliveryTier.DIGEST, score=0.4)
        pushed = finding("p")
        pushed.delivered_to = ("a",)
        overflow = finding("o", score=0.9)
        pull = finding("pull", tier=DeliveryTier.PULL_ONLY)
        old = finding("old", tier=DeliveryTier.DIGEST)
        old.digested_to = ("a",)
        result = digest_for([digest, pushed, overflow, pull, old], ADMIN, now=NOW)
        assert [f.key for f in result] == ["o", "d"]

    def test_categories_apply(self) -> None:
        digest = finding("d", tier=DeliveryTier.DIGEST)
        assert digest_for([digest], MEMBER, now=NOW) == []


class TestTexts:
    def test_languages(self) -> None:
        assert language_of("de-DE") == "de"
        assert language_of("en-GB") == "en"
        assert language_of(None) == "en"
        assert ui_text("later", "de") == "Später"

    def test_templates(self) -> None:
        item = finding("w")
        item.reason_key = "window_rain"
        item.reason_data = {"entity": "Bad", "minutes": 20}
        assert finding_text(item, "de") == "Regen in etwa 20 min und Bad ist offen"
        assert finding_text(item, "en") == "Rain in about 20 min and Bad is open"

    def test_numbers_in_baseline_texts(self) -> None:
        item = finding("b")
        item.reason_key = "baseline_day_high"
        item.reason_data = {
            "entity": "Gefriertruhe",
            "value": 2.88,
            "expected": 1450.0,
            "unit": "kWh",
        }
        assert finding_text(item, "de") == (
            "Gefriertruhe: gestern deutlich über normal "
            "(2,88 kWh statt etwa 1\u202f450 kWh)"
        )

    def test_fallback_to_the_stored_reason(self) -> None:
        item = finding("u")
        item.reason_key = "unknown_key"
        assert finding_text(item, "de") == "u reason"
        item.reason_key = "window_rain"
        item.reason_data = {}
        assert finding_text(item, "de") == "u reason"
