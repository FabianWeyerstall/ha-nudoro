"""Read rain from a Home Assistant style hourly forecast."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta
from typing import Any, Final

RAIN_CONDITIONS: Final = frozenset(
    {"rainy", "pouring", "lightning-rainy", "snowy-rainy", "hail"}
)
DEFAULT_HORIZON: Final = timedelta(hours=2)
DEFAULT_MIN_PROBABILITY: Final = 60


def _parse_time(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return None
    return None


def rain_expected_in(
    forecast: Sequence[Mapping[str, Any]],
    now: datetime,
    *,
    current_condition: str | None = None,
    horizon: timedelta = DEFAULT_HORIZON,
    min_probability: float = DEFAULT_MIN_PROBABILITY,
) -> timedelta | None:
    """Return how soon rain is expected, or None if not within the horizon.

    An hour counts as rainy when its condition is a rain condition or its
    precipitation probability reaches ``min_probability`` percent. Each
    forecast entry covers the hour starting at its ``datetime``.
    """
    if current_condition in RAIN_CONDITIONS:
        return timedelta(0)
    entries: list[tuple[datetime, Mapping[str, Any]]] = []
    for item in forecast:
        start = _parse_time(item.get("datetime"))
        if start is not None:
            entries.append((start, item))
    for start, item in sorted(entries, key=lambda entry: entry[0]):
        if start + timedelta(hours=1) <= now:
            continue
        if start - now > horizon:
            break
        probability = item.get("precipitation_probability")
        rainy = item.get("condition") in RAIN_CONDITIONS or (
            isinstance(probability, (int, float)) and probability >= min_probability
        )
        if rainy:
            return max(start - now, timedelta(0))
    return None
