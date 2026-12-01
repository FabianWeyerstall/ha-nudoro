"""How long windows and doors usually stay open, from the recorder.

Binary sensors have no long-term statistics, so this reads the state
history of the last weeks once a day and learns, per window and door, how
long it usually stays open. The core decides what that means.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timedelta
import logging
from typing import Any, Final

from homeassistant.components.recorder import get_instance, history
from homeassistant.core import HomeAssistant, State
from homeassistant.util import dt as dt_util

from ..core.snapshot import OpenHabit, learn_open_habit

_LOGGER = logging.getLogger(__name__)

# Long enough to see the usual, short enough to follow the seasons.
HISTORY_DAYS: Final = 28


def _changes(items: Iterable[State | dict[str, Any]]) -> list[tuple[datetime, str]]:
    """Turn recorder rows (full or minimal) into (time, state) pairs."""
    changes: list[tuple[datetime, str]] = []
    for item in items:
        if isinstance(item, State):
            changes.append((item.last_changed, item.state))
            continue
        when = item.get("last_changed")
        if isinstance(when, str):
            when = dt_util.parse_datetime(when)
        elif isinstance(when, (int, float)):
            when = dt_util.utc_from_timestamp(when)
        if isinstance(when, datetime) and "state" in item:
            changes.append((when, str(item["state"])))
    changes.sort(key=lambda change: change[0])
    return changes


class OpeningHistory:
    """The learned open times of windows, doors and gates."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Start without knowledge; ``async_refresh`` fills it."""
        self._hass = hass
        self.habits: dict[str, OpenHabit] = {}
        self.refreshed_at: datetime | None = None

    async def async_refresh(self, entity_ids: list[str], now: datetime) -> None:
        """Read the last weeks of history and learn the usual open times."""
        if "recorder" not in self._hass.config.components or not entity_ids:
            return
        start = now - timedelta(days=HISTORY_DAYS)

        def read() -> dict[str, list[State | dict[str, Any]]]:
            return history.get_significant_states(
                self._hass,
                start,
                now,
                entity_ids,
                include_start_time_state=True,
                significant_changes_only=False,
                minimal_response=True,
                no_attributes=True,
            )

        try:
            rows = await get_instance(self._hass).async_add_executor_job(read)
        except Exception:  # A missing history must not stop Nudoro.
            _LOGGER.debug("Could not read the history of openings", exc_info=True)
            return
        self.habits = {
            entity_id: learn_open_habit(_changes(items))
            for entity_id, items in rows.items()
        }
        self.refreshed_at = now

    def describe(self, entity_id: str) -> dict[str, Any] | None:
        """Return what was learned for one opening, for the panel."""
        if (habit := self.habits.get(entity_id)) is None:
            return None
        return {
            "count": habit.count,
            "usual_minutes": max(1, int(habit.usual.total_seconds() // 60)),
            "limit_minutes": int(habit.limit().total_seconds() // 60),
            "ready": habit.ready,
        }
