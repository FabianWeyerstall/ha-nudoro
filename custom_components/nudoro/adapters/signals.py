"""Read Home Assistant state into the core's snapshot and weather inputs."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime, timedelta
import logging
from typing import Any, Final

from homeassistant.const import ATTR_DEVICE_CLASS, ATTR_UNIT_OF_MEASUREMENT
from homeassistant.core import HomeAssistant, State
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import (
    area_registry as ar,
    device_registry as dr,
    entity_registry as er,
)
from homeassistant.util import dt as dt_util

from ..core.baseline import BaselineReading
from ..core.snapshot import EntitySnapshot, HouseSnapshot, OpenHabit
from ..core.weather import rain_expected_in

_LOGGER = logging.getLogger(__name__)

# Domains whose entities can matter to a detector.
WATCHED_DOMAINS: Final = (
    "binary_sensor",
    "sensor",
    "cover",
    "person",
    "lock",
    "switch",
    "input_boolean",
    "fan",
    "climate",
)

# Attributes copied into the snapshot, per domain.
_EXTRA_ATTRIBUTES: Final = {
    "climate": ("hvac_action", "current_temperature", "temperature"),
}
# In these domains only entities with a device class are useful.
_NEEDS_DEVICE_CLASS: Final = frozenset({"binary_sensor", "sensor", "cover"})


def build_snapshot(
    hass: HomeAssistant,
    now: datetime,
    rain_in: timedelta | None,
    baselines: Mapping[str, BaselineReading] | None = None,
    outdoor_days: Mapping[date, float] | None = None,
    extra_labels: Mapping[str, frozenset[str]] | None = None,
    *,
    keep_all: bool = False,
    open_habits: Mapping[str, OpenHabit] | None = None,
    origins: Mapping[str, tuple[str, str | None]] | None = None,
) -> HouseSnapshot:
    """Build the core's snapshot from the state machine and registries."""
    entity_registry = er.async_get(hass)
    device_registry = dr.async_get(hass)
    who = OriginLookup(hass)
    area_registry = ar.async_get(hass)
    entities: list[EntitySnapshot] = []
    for state in hass.states.async_all(WATCHED_DOMAINS):
        device_class = state.attributes.get(ATTR_DEVICE_CLASS)
        entry = entity_registry.async_get(state.entity_id)
        chosen = (extra_labels or {}).get(state.entity_id, frozenset())
        if (
            not keep_all
            and state.domain in _NEEDS_DEVICE_CLASS
            and device_class is None
            and not chosen
            and (
                entry is None
                or not any(label.startswith("nudoro_") for label in entry.labels)
            )
        ):
            # Without a device class only devices chosen by hand count.
            continue
        labels: set[str] = set(chosen)
        area_id: str | None = None
        device_id: str | None = None
        device_name: str | None = None
        platform: str | None = None
        entity_category: str | None = None
        if entry is not None:
            labels |= entry.labels
            entity_category = entry.entity_category
            area_id = entry.area_id
            device_id = entry.device_id
            platform = entry.platform
            if entry.device_id and (
                device := device_registry.async_get(entry.device_id)
            ):
                labels |= device.labels
                area_id = area_id or device.area_id
                device_name = device.name_by_user or device.name
        area = area_registry.async_get_area(area_id) if area_id else None
        entities.append(
            EntitySnapshot(
                entity_id=state.entity_id,
                state=state.state,
                last_changed=state.last_changed,
                origin=(origin := (origins or {}).get(state.entity_id) or who(state))[
                    0
                ],
                origin_name=origin[1],
                name=state.name,
                device_class=device_class,
                area=area.name if area else None,
                labels=frozenset(labels),
                device_id=device_id,
                device_name=device_name,
                platform=platform,
                unit=state.attributes.get(ATTR_UNIT_OF_MEASUREMENT),
                state_class=state.attributes.get("state_class"),
                last_reported=state.last_reported,
                entity_category=None
                if entity_category is None
                else str(entity_category),
                extra={
                    key: state.attributes[key]
                    for key in _EXTRA_ATTRIBUTES.get(state.domain, ())
                    if key in state.attributes
                },
            )
        )
    return HouseSnapshot(
        now=now,
        entities=tuple(entities),
        rain_expected_in=rain_in,
        baselines=baselines or {},
        timezone=dt_util.get_default_time_zone(),
        outdoor_days=outdoor_days or {},
        open_habits=open_habits or {},
    )


async def async_rain_expected_in(
    hass: HomeAssistant, weather_entity: str, now: datetime
) -> timedelta | None:
    """Ask the weather entity for its hourly forecast and read the rain from it.

    Any problem with the weather entity means "no rain known", never an error:
    the rain detector then simply stays quiet.
    """
    state = hass.states.get(weather_entity)
    if state is None:
        return None
    forecast: list[dict[str, Any]] = []
    try:
        response = await hass.services.async_call(
            "weather",
            "get_forecasts",
            {"entity_id": weather_entity, "type": "hourly"},
            blocking=True,
            return_response=True,
        )
    except HomeAssistantError as err:
        _LOGGER.debug("No hourly forecast from %s: %s", weather_entity, err)
    else:
        entity_response = (response or {}).get(weather_entity) or {}
        if isinstance(entity_response, dict):
            raw = entity_response.get("forecast") or []
            forecast = [item for item in raw if isinstance(item, dict)]
    return rain_expected_in(forecast, now, current_condition=state.state)


class OriginLookup:
    """Tell who made a state change: a person, an automation or the device.

    Home Assistant hands every change a context: a person's changes carry
    their user, an automation's or script's carry the event that started it.
    A change with neither came from the device itself.
    """

    def __init__(self, hass: HomeAssistant) -> None:
        self._hass = hass
        self._people: dict[str, str] | None = None
        self._runs: dict[str, str] | None = None

    def __call__(self, state: State) -> tuple[str, str | None]:
        context = state.context
        if context.user_id:
            if self._people is None:
                self._people = {
                    str(person.attributes["user_id"]): person.name
                    for person in self._hass.states.async_all("person")
                    if person.attributes.get("user_id")
                }
            return "person", self._people.get(context.user_id)
        if context.parent_id:
            if self._runs is None:
                self._runs = {
                    run.context.id: run.name
                    for run in self._hass.states.async_all(("automation", "script"))
                }
            return "automation", self._runs.get(context.id)
        return "device", None
