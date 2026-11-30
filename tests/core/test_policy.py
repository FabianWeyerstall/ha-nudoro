"""Tests for the safety policy."""

from __future__ import annotations

import pytest

from custom_components.nudoro.core.policy import (
    DANGER_LABEL,
    ConfirmationChannel,
    EntityTraits,
    SafetyPolicy,
)

POLICY = SafetyPolicy()


@pytest.mark.parametrize(
    "traits",
    [
        EntityTraits("lock.front_door"),
        EntityTraits("alarm_control_panel.house"),
        EntityTraits("siren.garden"),
        EntityTraits("valve.main_water"),
        EntityTraits("cover.garage_door", device_class="garage"),
        EntityTraits("cover.yard_gate", device_class="gate"),
        EntityTraits("cover.patio_door", device_class="door"),
        EntityTraits("switch.oven", labels=frozenset({DANGER_LABEL})),
    ],
    ids=lambda traits: traits.entity_id,
)
def test_critical_entities(traits: EntityTraits) -> None:
    """Locks, alarms, sirens, valves, doors and labelled devices are critical."""
    decision = POLICY.evaluate(traits, automation_allowed_by_admin=True)
    assert decision.critical
    assert not decision.may_run_automatically
    assert decision.confirmation_channels == {ConfirmationChannel.APP}


@pytest.mark.parametrize(
    "traits",
    [
        EntityTraits("cover.living_room_shutter", device_class="shutter"),
        EntityTraits("light.kitchen"),
        EntityTraits("switch.pool_pump"),
    ],
    ids=lambda traits: traits.entity_id,
)
def test_ordinary_entities(traits: EntityTraits) -> None:
    """Ordinary entities accept app and voice confirmation."""
    decision = POLICY.evaluate(traits)
    assert not decision.critical
    assert not decision.may_run_automatically
    assert decision.confirmation_channels == set(ConfirmationChannel)


def test_automatic_run_needs_admin_permission() -> None:
    """Without the admin's permission, nothing runs on its own."""
    traits = EntityTraits("light.kitchen")
    assert not POLICY.evaluate(traits).may_run_automatically
    assert POLICY.evaluate(
        traits, automation_allowed_by_admin=True
    ).may_run_automatically


def test_extra_labels_only_make_it_stricter() -> None:
    """Extra labels add critical entities; the built-in label still counts."""
    policy = SafetyPolicy(extra_danger_labels=frozenset({"heater"}))
    assert policy.is_critical(EntityTraits("switch.x", labels=frozenset({"heater"})))
    assert policy.is_critical(
        EntityTraits("switch.y", labels=frozenset({DANGER_LABEL}))
    )
    assert not policy.is_critical(EntityTraits("switch.z"))
