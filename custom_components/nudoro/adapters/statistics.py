"""Read hourly long-term statistics from the recorder for the baseline detector.

Profiles are rebuilt once a day from eight weeks of history; the recent hours
are read every hour. Both run in the recorder's own executor. Without the
recorder, or for sensors without statistics, the baseline detector simply has
nothing to judge.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import UTC, datetime, time, timedelta
import logging
from typing import Any, Final

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import (
    get_metadata,
    statistics_during_period,
)
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from ..core.baseline import (
    LOOKBACK,
    Aggregation,
    BaselineReading,
    HourValue,
    Profile,
    baseline_aggregation,
    build_profile,
)
from ..core.snapshot import HouseSnapshot

_LOGGER = logging.getLogger(__name__)

# Statistics are read in chunks so one query never gets huge.
_CHUNK: Final = 25


def _chunks(items: list[str], size: int) -> Iterable[list[str]]:
    for index in range(0, len(items), size):
        yield items[index : index + size]


def _local_midnight(now: datetime, days_back: int) -> datetime:
    tz = dt_util.get_default_time_zone()
    day = now.astimezone(tz).date() - timedelta(days=days_back)
    return datetime.combine(day, time(), tzinfo=tz).astimezone(UTC)


def _hour_values(
    rows: Iterable[Mapping[str, Any]], aggregation: Aggregation
) -> list[HourValue]:
    values: list[HourValue] = []
    for row in rows:
        raw = row.get(aggregation.value)
        start = row.get("start")
        if raw is None or start is None:
            continue
        if isinstance(start, datetime):
            start_at = start
        else:
            start_at = datetime.fromtimestamp(float(start), UTC)
        values.append(HourValue(start=start_at, value=float(raw)))
    return values


class BaselineSource:
    """Keeps the profiles and recent hours of all watched sensors."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Start empty; nothing is read until a refresh."""
        self.hass = hass
        self._watched: dict[str, Aggregation] = {}
        self._units: dict[str, str | None] = {}
        self._profiles: dict[str, Profile] = {}
        self._recent: dict[str, tuple[HourValue, ...]] = {}
        self.profiled_at: datetime | None = None
        self.refreshed_at: datetime | None = None

    @property
    def available(self) -> bool:
        """Return whether the recorder is there to read from."""
        return "recorder" in self.hass.config.components

    @property
    def readings(self) -> dict[str, BaselineReading]:
        """Return what the detector sees: one reading per watched sensor."""
        return {
            entity_id: BaselineReading(
                entity_id=entity_id,
                aggregation=aggregation,
                unit=self._units.get(entity_id),
                profile=self._profiles.get(entity_id, Profile()),
                recent=self._recent.get(entity_id, ()),
            )
            for entity_id, aggregation in self._watched.items()
            if entity_id in self._profiles
        }

    def status(self) -> dict[str, Any]:
        """Return a summary for the panel and diagnostics."""
        ready = sum(1 for profile in self._profiles.values() if profile.ready)
        return {
            "available": self.available,
            "watched": len(self._watched),
            "ready": ready,
            "learning": len(self._watched) - ready,
            "profiled_at": None
            if self.profiled_at is None
            else self.profiled_at.isoformat(),
            "refreshed_at": None
            if self.refreshed_at is None
            else self.refreshed_at.isoformat(),
        }

    async def async_refresh_profiles(
        self, snapshot: HouseSnapshot, now: datetime
    ) -> None:
        """Choose the watched sensors and rebuild their profiles."""
        if not self.available:
            return
        watched = {
            entity.entity_id: aggregation
            for entity in snapshot.entities
            if (aggregation := baseline_aggregation(entity, snapshot)) is not None
        }
        ids = sorted(watched)
        units: dict[str, str | None] = {
            entity_id: (entity.unit if (entity := snapshot.get(entity_id)) else None)
            for entity_id in ids
        }
        profiles: dict[str, Profile] = {}
        end = _local_midnight(now, 1)
        start = end - LOOKBACK
        tz = dt_util.get_default_time_zone()
        recorder = get_instance(self.hass)
        for chunk in _chunks(ids, _CHUNK):
            try:
                metadata = await recorder.async_add_executor_job(
                    _read_metadata, self.hass, set(chunk)
                )
                rows = await recorder.async_add_executor_job(
                    _read_hours, self.hass, start, end, set(chunk)
                )
            except Exception:
                _LOGGER.warning(
                    "Could not read statistics for %s", chunk, exc_info=True
                )
                continue
            for entity_id in chunk:
                if entity_id not in metadata:
                    continue
                if unit := metadata[entity_id]:
                    units[entity_id] = unit
                profiles[entity_id] = build_profile(
                    _hour_values(rows.get(entity_id, []), watched[entity_id]),
                    tz,
                    units[entity_id],
                    watched[entity_id],
                )
        self._watched = {key: watched[key] for key in profiles}
        self._units = units
        self._profiles = profiles
        self.profiled_at = now
        await self.async_refresh_recent(now)

    async def async_refresh_recent(self, now: datetime) -> None:
        """Read the completed hours since yesterday's local midnight."""
        if not self.available or not self._watched:
            return
        start = _local_midnight(now, 1)
        recorder = get_instance(self.hass)
        recent: dict[str, tuple[HourValue, ...]] = {}
        for chunk in _chunks(sorted(self._watched), _CHUNK):
            try:
                rows = await recorder.async_add_executor_job(
                    _read_hours, self.hass, start, now, set(chunk)
                )
            except Exception:
                _LOGGER.warning(
                    "Could not read statistics for %s", chunk, exc_info=True
                )
                continue
            for entity_id in chunk:
                recent[entity_id] = tuple(
                    _hour_values(rows.get(entity_id, []), self._watched[entity_id])
                )
        self._recent = recent
        self.refreshed_at = now


def _read_metadata(hass: HomeAssistant, ids: set[str]) -> dict[str, str | None]:
    return {
        statistic_id: meta.get("unit_of_measurement")
        for statistic_id, (_, meta) in get_metadata(hass, statistic_ids=ids).items()
    }


def _read_hours(
    hass: HomeAssistant, start: datetime, end: datetime, ids: set[str]
) -> dict[str, list[Any]]:
    return statistics_during_period(
        hass, start, end, ids, "hour", None, {"mean", "change"}
    )
