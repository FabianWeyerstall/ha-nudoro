"""The running Nudoro instance: evaluates the home and keeps the findings."""

from __future__ import annotations

from datetime import datetime, timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_STATE_CHANGED
from homeassistant.core import (
    CALLBACK_TYPE,
    Event,
    EventStateChangedData,
    HomeAssistant,
    callback,
)
from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .adapters.signals import WATCHED_DOMAINS, async_rain_expected_in, build_snapshot
from .const import (
    CONF_DETECTORS,
    CONF_SHADOW_MODE,
    CONF_WEATHER_ENTITY,
    DEFAULT_SHADOW_MODE,
    EVALUATION_INTERVAL,
    EVENT_FINDING,
    SAVE_DELAY,
    STATE_CHANGE_COOLDOWN,
    STORAGE_KEY,
    STORAGE_VERSION,
    WEATHER_REFRESH_INTERVAL,
    signal_updated,
)
from .core.detectors import DETECTOR_IDS, Detector, build_detectors
from .core.engine import Engine
from .core.models import Finding
from .core.policy import SafetyPolicy
from .core.store import FindingStore

_LOGGER = logging.getLogger(__name__)

_WATCHED_PREFIXES = tuple(f"{domain}." for domain in WATCHED_DOMAINS)

type NudoroConfigEntry = ConfigEntry[NudoroRuntime]


class NudoroRuntime:
    """Everything that lives while the config entry is loaded."""

    def __init__(self, hass: HomeAssistant, entry: NudoroConfigEntry) -> None:
        """Set up the runtime from the entry's options. Nothing runs yet."""
        self.hass = hass
        self.entry = entry
        options = entry.options
        self.shadow_mode: bool = options.get(CONF_SHADOW_MODE, DEFAULT_SHADOW_MODE)
        self.weather_entity: str | None = options.get(CONF_WEATHER_ENTITY)
        self.detectors: list[Detector] = build_detectors(
            options.get(CONF_DETECTORS, DETECTOR_IDS)
        )
        self.policy = SafetyPolicy()
        self.store = FindingStore()
        self.engine = Engine(self.store, shadow_mode=self.shadow_mode)
        self.last_run: datetime | None = None
        self.rain_expected_in: timedelta | None = None
        self._weather_checked_at: datetime | None = None
        self._storage: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self._debouncer = Debouncer(
            hass,
            _LOGGER,
            cooldown=STATE_CHANGE_COOLDOWN,
            immediate=False,
            function=self.async_evaluate,
        )
        self._unsubscribers: list[CALLBACK_TYPE] = []

    @property
    def signal(self) -> str:
        """Return the dispatcher signal for this entry."""
        return signal_updated(self.entry.entry_id)

    async def async_start(self) -> None:
        """Load stored findings and start watching the home."""
        if (data := await self._storage.async_load()) is not None:
            self.store = FindingStore.from_dict(data)
            self.engine.store = self.store
        self._unsubscribers.append(
            async_track_time_interval(
                self.hass,
                self._async_interval,
                EVALUATION_INTERVAL,
                name="Nudoro evaluation",
            )
        )
        self._unsubscribers.append(
            self.hass.bus.async_listen(
                EVENT_STATE_CHANGED,
                self._handle_state_changed,
                event_filter=self._is_watched,
            )
        )
        self._unsubscribers.append(async_at_started(self.hass, self._async_started))

    async def async_stop(self) -> None:
        """Stop watching and save the findings right away."""
        while self._unsubscribers:
            self._unsubscribers.pop()()
        self._debouncer.async_shutdown()
        await self._storage.async_save(self.store.to_dict())

    async def async_evaluate(self) -> None:
        """Take a snapshot of the home and run all enabled detectors."""
        now = dt_util.utcnow()
        await self._async_refresh_weather(now)
        snapshot = build_snapshot(self.hass, now, self.rain_expected_in)
        result = self.engine.run(snapshot, self.detectors)
        self.last_run = now
        if result.changed:
            self.store.prune(now)
            self._storage.async_delay_save(self.store.to_dict, SAVE_DELAY)
            for finding in result.new:
                self.hass.bus.async_fire(EVENT_FINDING, _event_data(finding))
        async_dispatcher_send(self.hass, self.signal)

    @callback
    def async_store_changed(self) -> None:
        """Save soon and refresh sensors after a person changed a finding."""
        self._storage.async_delay_save(self.store.to_dict, SAVE_DELAY)
        async_dispatcher_send(self.hass, self.signal)

    async def _async_refresh_weather(self, now: datetime) -> None:
        if self.weather_entity is None:
            self.rain_expected_in = None
            return
        if (
            self._weather_checked_at is not None
            and now - self._weather_checked_at < WEATHER_REFRESH_INTERVAL
        ):
            return
        self.rain_expected_in = await async_rain_expected_in(
            self.hass, self.weather_entity, now
        )
        self._weather_checked_at = now

    async def _async_started(self, _hass: HomeAssistant) -> None:
        await self.async_evaluate()

    async def _async_interval(self, _now: datetime) -> None:
        await self.async_evaluate()

    @callback
    def _is_watched(self, event_data: EventStateChangedData) -> bool:
        return event_data["entity_id"].startswith(_WATCHED_PREFIXES)

    @callback
    def _handle_state_changed(self, _event: Event[EventStateChangedData]) -> None:
        self._debouncer.async_schedule_call()


def _event_data(finding: Finding) -> dict[str, Any]:
    return {
        "key": finding.key,
        "detector": finding.detector,
        "category": finding.category.value,
        "severity": finding.severity.value,
        "reason": finding.reason,
        "reason_key": finding.reason_key,
        "reason_data": dict(finding.reason_data),
        "score": finding.score,
        "tier": None if finding.tier is None else finding.tier.value,
        "shadow": finding.shadow,
        "entity_ids": list(finding.entity_ids),
        "areas": list(finding.areas),
    }
