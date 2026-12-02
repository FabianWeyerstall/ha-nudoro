"""What every detector has in common."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import replace
from datetime import datetime
from typing import Any, Protocol

from ..models import Category, Finding
from ..snapshot import EntitySnapshot, HouseSnapshot


class Detector(Protocol):
    """Turns a snapshot of the home into candidate findings.

    A detector is level-triggered: it returns every situation that is true
    right now. The engine works out which ones are new and closes findings
    whose situation is gone. ``open_keys`` lists the detector's findings that
    are still open, so it can apply hysteresis (stay open a little longer
    than it would open).
    """

    id: str

    def evaluate(
        self, snapshot: HouseSnapshot, open_keys: frozenset[str]
    ) -> list[Finding]:
        """Return the candidate findings for this snapshot."""
        ...


def entity_finding(
    detector_id: str,
    entity: EntitySnapshot,
    *,
    category: Category,
    reason: str,
    reason_data: Mapping[str, Any],
    urgency: float,
    importance: float,
    detected_at: datetime,
    name: str | None = None,
) -> Finding:
    """Build a finding about one entity, keyed by detector and entity.

    ``name`` is what the hint calls the thing; it defaults to the entity's name.
    """
    return Finding(
        key=f"{detector_id}:{entity.entity_id}",
        detector=detector_id,
        category=category,
        reason=reason,
        reason_key=detector_id,
        reason_data={"entity": name or entity.display_name, **reason_data},
        urgency=min(max(urgency, 0.0), 1.0),
        importance=min(max(importance, 0.0), 1.0),
        areas=(entity.area,) if entity.area else (),
        entity_ids=(entity.entity_id,),
        detected_at=detected_at,
    )


def by_device(entities: Iterable[EntitySnapshot]) -> dict[str, list[EntitySnapshot]]:
    """Group entities by their device; entities without one stand alone."""
    devices: dict[str, list[EntitySnapshot]] = {}
    for entity in entities:
        devices.setdefault(entity.device_id or entity.entity_id, []).append(entity)
    return devices


def device_finding(
    detector_id: str,
    entities: Sequence[EntitySnapshot],
    *,
    category: Category,
    reason: str,
    reason_data: Mapping[str, Any],
    urgency: float,
    importance: float,
    detected_at: datetime,
) -> Finding:
    """Build one finding about a device and the entities of it concerned.

    A sensor with temperature, humidity and battery that drops out is one
    device, so it is one finding, named after the device.
    """
    first = entities[0]
    finding = entity_finding(
        detector_id,
        first,
        category=category,
        reason=reason,
        reason_data={**reason_data, "count": len(entities)}
        if len(entities) > 1
        else reason_data,
        urgency=urgency,
        importance=importance,
        detected_at=detected_at,
        name=first.owner_name,
    )
    if first.device_id is None:
        return finding
    return replace(
        finding,
        key=f"{detector_id}:device:{first.device_id}",
        entity_ids=tuple(e.entity_id for e in entities),
    )
