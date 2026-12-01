"""Detectors for windows, doors and garage doors."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import timedelta
from types import MappingProxyType
from typing import Final, Literal

from ..models import Category, Finding
from ..snapshot import EntitySnapshot, HouseSnapshot, is_excluded
from .base import entity_finding

OpeningKind = Literal["window", "door", "garage"]

_BINARY_SENSOR_KINDS: Final[Mapping[str, OpeningKind]] = MappingProxyType(
    {"window": "window", "door": "door", "garage_door": "garage"}
)
_COVER_KINDS: Final[Mapping[str, OpeningKind]] = MappingProxyType(
    {"window": "window", "door": "door", "garage": "garage", "gate": "garage"}
)
_COVER_OPEN_STATES: Final = frozenset({"open", "opening"})
# Added by hand in the panel: a contact Nudoro did not recognise.
OPENING_LABEL: Final = "nudoro_opening"
_GARAGE_PARTS: Final = (
    "garage",
    "gate",
    "hoftor",
    "gartentor",
    "einfahrt",
    "_tor",
    "tor_",
)
_DOOR_PARTS: Final = ("tür", "tuer", "door")


def _guess_kind(entity: EntitySnapshot) -> OpeningKind:
    text = f"{entity.entity_id} {entity.name} {entity.device_name or ''}".lower()
    if any(part in text for part in _GARAGE_PARTS):
        return "garage"
    if any(part in text for part in _DOOR_PARTS):
        return "door"
    return "window"


def opening_kind(entity: EntitySnapshot) -> OpeningKind | None:
    """Return whether an entity is a window, door or garage door, or None."""
    if entity.domain not in ("binary_sensor", "cover") or is_excluded(
        entity, "openings"
    ):
        return None
    kinds = _BINARY_SENSOR_KINDS if entity.domain == "binary_sensor" else _COVER_KINDS
    if entity.device_class in kinds:
        return kinds[entity.device_class]
    if OPENING_LABEL in entity.labels:
        return _guess_kind(entity)
    return None


def openings(snapshot: HouseSnapshot) -> list[tuple[EntitySnapshot, OpeningKind]]:
    """Return every window, door and garage door with its kind."""
    return [
        (entity, kind)
        for entity in snapshot.entities
        if (kind := opening_kind(entity)) is not None
    ]


def open_openings(snapshot: HouseSnapshot) -> list[tuple[EntitySnapshot, OpeningKind]]:
    """Return every open window, door and garage door with its kind."""
    return [
        (entity, kind)
        for entity, kind in openings(snapshot)
        if (
            entity.state == "on"
            if entity.domain == "binary_sensor"
            else entity.state in _COVER_OPEN_STATES
        )
    ]


@dataclass(frozen=True)
class WindowRainDetector:
    """A window is open and rain is on its way."""

    id: str = "window_rain"
    horizon: timedelta = timedelta(minutes=60)

    def evaluate(
        self, snapshot: HouseSnapshot, open_keys: frozenset[str]
    ) -> list[Finding]:
        """Report open windows when rain is expected within the horizon."""
        rain_in = snapshot.rain_expected_in
        if rain_in is None:
            return []
        findings: list[Finding] = []
        horizon_min = self.horizon.total_seconds() / 60
        minutes = int(rain_in.total_seconds() // 60)
        for entity, kind in open_openings(snapshot):
            if kind != "window":
                continue
            key = f"{self.id}:{entity.entity_id}"
            # Hysteresis: a forecast that drifts a little later keeps it open.
            limit = self.horizon * 1.5 if key in open_keys else self.horizon
            if rain_in > limit:
                continue
            findings.append(
                entity_finding(
                    self.id,
                    entity,
                    category=Category.WEATHER_BUILDING,
                    reason=(
                        f"Rain expected in about {minutes} min "
                        f"and {entity.display_name} is open"
                    ),
                    reason_data={"minutes": minutes},
                    urgency=max(0.5, 1.0 - minutes / (2 * horizon_min)),
                    importance=0.6,
                    detected_at=snapshot.now,
                )
            )
        return findings


def _default_open_limits() -> Mapping[OpeningKind, timedelta]:
    return MappingProxyType(
        {
            "window": timedelta(minutes=120),
            "door": timedelta(minutes=15),
            "garage": timedelta(minutes=15),
        }
    )


@dataclass(frozen=True)
class OpenTooLongDetector:
    """A window, door or garage door has been open for too long."""

    id: str = "open_too_long"
    limits: Mapping[OpeningKind, timedelta] = field(
        default_factory=_default_open_limits, hash=False
    )

    def evaluate(
        self, snapshot: HouseSnapshot, open_keys: frozenset[str]
    ) -> list[Finding]:
        """Report openings that stayed open past their limit."""
        findings: list[Finding] = []
        for entity, kind in open_openings(snapshot):
            limit = self.limits[kind]
            elapsed = entity.unchanged_for(snapshot.now)
            if elapsed < limit:
                continue
            ratio = elapsed / limit
            minutes = int(elapsed.total_seconds() // 60)
            is_entry = kind in ("door", "garage")
            findings.append(
                entity_finding(
                    self.id,
                    entity,
                    category=(
                        Category.SECURITY if is_entry else Category.WEATHER_BUILDING
                    ),
                    reason=f"{entity.display_name} has been open for {minutes} min",
                    reason_data={"minutes": minutes},
                    urgency=0.3 + 0.2 * (ratio - 1.0),
                    importance=0.7 if is_entry else 0.4,
                    detected_at=snapshot.now,
                )
            )
        return findings


@dataclass(frozen=True)
class NobodyHomeOpenDetector:
    """Everybody left, but something is still open."""

    id: str = "nobody_home_open"

    def evaluate(
        self, snapshot: HouseSnapshot, open_keys: frozenset[str]
    ) -> list[Finding]:
        """Report open openings while nobody is home."""
        if not snapshot.nobody_home:
            return []
        return [
            entity_finding(
                self.id,
                entity,
                category=Category.SECURITY,
                reason=f"Nobody is home and {entity.display_name} is open",
                reason_data={},
                urgency=0.9,
                importance=0.7 if kind == "window" else 0.9,
                detected_at=snapshot.now,
            )
            for entity, kind in open_openings(snapshot)
        ]
