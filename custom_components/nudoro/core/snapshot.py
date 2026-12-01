"""A snapshot of the home at one moment: what detectors look at.

The Home Assistant layer builds the snapshot from its state machine and
registries. Detectors only ever see this plain data.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta, tzinfo
from typing import TYPE_CHECKING, Any, Final

if TYPE_CHECKING:
    from .baseline import BaselineReading

# Users put this label on entities Nudoro should never look at.
IGNORE_LABEL: Final = "nudoro_ignore"


def exclude_label(group: str) -> str:
    """Return the label that takes an entity out of one group only."""
    return f"nudoro_no_{group}"


def is_excluded(entity: EntitySnapshot, group: str) -> bool:
    """Return whether an entity is ignored, or taken out of this group."""
    return IGNORE_LABEL in entity.labels or exclude_label(group) in entity.labels


UNAVAILABLE_STATES: Final = frozenset({"unavailable", "unknown"})


# Fewer openings than this in the window of history: use the fixed limits.
MIN_OPENINGS: Final = 10
_OPEN_STATES: Final = frozenset({"on", "open", "opening"})
_CLOSED_STATES: Final = frozenset({"off", "closed", "closing"})


@dataclass(frozen=True)
class OpenHabit:
    """How long a window or door usually stays open, from the last weeks."""

    count: int
    median: timedelta
    usual: timedelta

    @property
    def ready(self) -> bool:
        """Return whether there were enough openings to trust the habit."""
        return self.count >= MIN_OPENINGS

    def limit(self) -> timedelta:
        """Return how long it may stay open before it is unusual.

        Half again as long as it usually stays open (90 % of the openings),
        and at least ten minutes more than that.
        """
        limit = max(self.usual * 1.5, self.usual + timedelta(minutes=10))
        return min(max(limit, timedelta(minutes=5)), timedelta(hours=24))


def learn_open_habit(changes: Sequence[tuple[datetime, str]]) -> OpenHabit:
    """Learn how long something usually stays open from its state changes.

    ``changes`` are (time, state) pairs in time order. Openings shorter than
    30 seconds are bounces; openings that end in "unavailable" are unknown
    and left out, as is the one still open now.
    """
    durations: list[timedelta] = []
    opened: datetime | None = None
    for when, state in changes:
        if state in _OPEN_STATES:
            if opened is None:
                opened = when
        elif state in _CLOSED_STATES:
            if opened is not None and when - opened >= timedelta(seconds=30):
                durations.append(when - opened)
            opened = None
        else:
            opened = None
    if not durations:
        return OpenHabit(0, timedelta(0), timedelta(0))
    durations.sort()
    middle = durations[len(durations) // 2]
    usual = durations[min(len(durations) - 1, int(len(durations) * 0.9))]
    return OpenHabit(len(durations), middle, usual)


@dataclass(frozen=True)
class EntitySnapshot:
    """One entity as a detector sees it."""

    entity_id: str
    state: str
    last_changed: datetime
    name: str = ""
    device_class: str | None = None
    area: str | None = None
    labels: frozenset[str] = field(default_factory=frozenset)
    device_id: str | None = None
    device_name: str | None = None
    # The integration that provides the entity, for example "zha".
    platform: str | None = None
    unit: str | None = None
    # "measurement", "total" or "total_increasing" for sensors with statistics.
    state_class: str | None = None
    # When the device last sent a value, even an unchanged one.
    last_reported: datetime | None = None
    # "diagnostic" or "config" for entities that describe the device itself.
    entity_category: str | None = None
    # A few attributes detectors need, such as a thermostat's temperatures.
    extra: Mapping[str, Any] = field(default_factory=dict, hash=False)
    # Who made the last change: "person", "automation" or "device", and
    # the person's or automation's name when known.
    origin: str | None = None
    origin_name: str | None = None

    @property
    def domain(self) -> str:
        """Return the domain part of the entity ID."""
        return self.entity_id.split(".", 1)[0]

    @property
    def display_name(self) -> str:
        """Return the friendly name, falling back to the entity ID."""
        return self.name or self.entity_id

    @property
    def owner_name(self) -> str:
        """Return the device's name, falling back to the entity's name.

        "Key ring" reads better than "Key ring Battery low" in a hint about
        the device as a whole.
        """
        return self.device_name or self.display_name

    @property
    def available(self) -> bool:
        """Return whether the entity currently reports a real state."""
        return self.state not in UNAVAILABLE_STATES

    @property
    def numeric(self) -> float | None:
        """Return the state as a number, or None if it is not one."""
        try:
            return float(self.state)
        except (TypeError, ValueError):
            return None

    def unchanged_for(self, now: datetime) -> timedelta:
        """Return how long the state has not changed."""
        return now - self.last_changed

    def silent_for(self, now: datetime) -> timedelta:
        """Return how long the device has not sent any value."""
        return now - max(self.last_reported or self.last_changed, self.last_changed)


@dataclass(frozen=True)
class HouseSnapshot:
    """Everything detectors know about the home at ``now``."""

    now: datetime
    entities: tuple[EntitySnapshot, ...] = ()
    # Time until rain is expected; None means no rain expected or unknown.
    rain_expected_in: timedelta | None = None
    # Normal values and recent hours per sensor, from long-term statistics.
    baselines: Mapping[str, BaselineReading] = field(default_factory=dict, hash=False)
    # The home's time zone: weekdays and hours of day are local.
    timezone: tzinfo = UTC
    # Daily mean outdoor temperature by local day, if a thermometer was found.
    outdoor_days: Mapping[date, float] = field(default_factory=dict, hash=False)
    # How long each window and door is usually open, learned from history.
    open_habits: Mapping[str, OpenHabit] = field(default_factory=dict, hash=False)

    def relevant(
        self, domains: Iterable[str], device_classes: Iterable[str] | None = None
    ) -> list[EntitySnapshot]:
        """Return entities of the given domains and device classes.

        Entities labelled ``nudoro_ignore`` are always left out.
        """
        domain_set = frozenset(domains)
        class_set = frozenset(device_classes) if device_classes is not None else None
        return [
            entity
            for entity in self.entities
            if entity.domain in domain_set
            and IGNORE_LABEL not in entity.labels
            and (class_set is None or entity.device_class in class_set)
        ]

    def get(self, entity_id: str) -> EntitySnapshot | None:
        """Return one entity by its ID."""
        for entity in self.entities:
            if entity.entity_id == entity_id:
                return entity
        return None

    def device_entities(self, device_id: str | None) -> list[EntitySnapshot]:
        """Return all entities of a device (none if the device is unknown)."""
        if device_id is None:
            return []
        return [entity for entity in self.entities if entity.device_id == device_id]

    @property
    def persons(self) -> list[EntitySnapshot]:
        """Return all person entities."""
        return self.relevant(["person"])

    @property
    def nobody_home(self) -> bool:
        """Return True only if persons exist and none of them is home.

        Persons whose location is unknown do not count as away.
        """
        persons = self.persons
        if not persons:
            return False
        return all(person.available and person.state != "home" for person in persons)
