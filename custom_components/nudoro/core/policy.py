"""Safety policy: what Nudoro may never do on its own.

The policy is fixed in code. Configuration can only make it stricter (more
labels count as dangerous), never weaker. AI tools go through it as well.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Final

# Domains whose entities are always critical.
CRITICAL_DOMAINS: Final = frozenset({"lock", "alarm_control_panel", "siren", "valve"})

# Covers with these device classes are critical: they open the house.
CRITICAL_COVER_DEVICE_CLASSES: Final = frozenset({"garage", "gate", "door"})

# Label users put on anything else that can be dangerous: oven, heater, gas.
DANGER_LABEL: Final = "nudoro_danger"


class ConfirmationChannel(StrEnum):
    """Where a person can confirm a proposed action."""

    APP = "app"  # Companion app button or the Nudoro panel
    VOICE = "voice"  # Answer on a voice satellite


@dataclass(frozen=True)
class EntityTraits:
    """What the policy needs to know about the entity an action targets."""

    entity_id: str
    device_class: str | None = None
    labels: frozenset[str] = field(default_factory=frozenset)

    @property
    def domain(self) -> str:
        """Return the domain part of the entity ID."""
        return self.entity_id.split(".", 1)[0]


@dataclass(frozen=True)
class ActionDecision:
    """The policy's answer for one proposed action."""

    critical: bool
    may_run_automatically: bool
    confirmation_channels: frozenset[ConfirmationChannel]
    reason: str


class SafetyPolicy:
    """Decide how an action on an entity may be carried out."""

    def __init__(self, extra_danger_labels: frozenset[str] = frozenset()) -> None:
        """Create the policy. Extra labels can only add to the built-in rules."""
        self._danger_labels = frozenset({DANGER_LABEL}) | extra_danger_labels

    def is_critical(self, traits: EntityTraits) -> bool:
        """Return whether acting on this entity can cause harm."""
        if traits.domain in CRITICAL_DOMAINS:
            return True
        if (
            traits.domain == "cover"
            and traits.device_class in CRITICAL_COVER_DEVICE_CLASSES
        ):
            return True
        return bool(traits.labels & self._danger_labels)

    def evaluate(
        self, traits: EntityTraits, *, automation_allowed_by_admin: bool = False
    ) -> ActionDecision:
        """Decide whether an action may run on its own and how to confirm it.

        Critical entities never run automatically and accept confirmation only
        in the app: a "yes" near a voice satellite can come from a TV or a
        guest.
        """
        if self.is_critical(traits):
            return ActionDecision(
                critical=True,
                may_run_automatically=False,
                confirmation_channels=frozenset({ConfirmationChannel.APP}),
                reason=f"{traits.entity_id} is critical: app confirmation only",
            )
        return ActionDecision(
            critical=False,
            may_run_automatically=automation_allowed_by_admin,
            confirmation_channels=frozenset(ConfirmationChannel),
            reason=(
                "automatic run allowed by admin"
                if automation_allowed_by_admin
                else "needs confirmation"
            ),
        )
