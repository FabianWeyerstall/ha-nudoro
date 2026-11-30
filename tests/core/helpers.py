"""Helpers to build snapshots in core tests."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from custom_components.nudoro.core.snapshot import EntitySnapshot, HouseSnapshot

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)


def entity(
    entity_id: str,
    state: str,
    *,
    device_class: str | None = None,
    since: timedelta = timedelta(0),
    name: str = "",
    area: str | None = None,
    labels: frozenset[str] = frozenset(),
    device_id: str | None = None,
    platform: str | None = None,
    unit: str | None = None,
    now: datetime = NOW,
) -> EntitySnapshot:
    """Build an entity whose state has not changed for ``since``."""
    return EntitySnapshot(
        entity_id=entity_id,
        state=state,
        last_changed=now - since,
        name=name,
        device_class=device_class,
        area=area,
        labels=labels,
        device_id=device_id,
        platform=platform,
        unit=unit,
    )


def snapshot(
    *entities: EntitySnapshot,
    rain_in: timedelta | None = None,
    now: datetime = NOW,
) -> HouseSnapshot:
    """Build a snapshot of the home."""
    return HouseSnapshot(now=now, entities=entities, rain_expected_in=rain_in)
