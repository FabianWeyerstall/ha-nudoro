"""The running Nudoro instance: evaluates the home, keeps and delivers findings."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from datetime import date, datetime, time, timedelta
import logging
from types import MappingProxyType
from typing import Any, Final

from homeassistant.config_entries import ConfigEntry, ConfigSubentry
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
from homeassistant.helpers.event import (
    async_call_later,
    async_track_time_change,
    async_track_time_interval,
)
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .adapters.channels import PushChannel, parse_action
from .adapters.history import OpeningHistory
from .adapters.signals import (
    WATCHED_DOMAINS,
    OriginLookup,
    async_rain_expected_in,
    build_snapshot,
)
from .adapters.statistics import BaselineSource
from .adapters.targets import notify_targets
from .const import (
    BASELINE_PROFILE_HOUR,
    BASELINE_PROFILE_MINUTE,
    BASELINE_RECENT_MINUTE,
    BASELINE_STARTUP_DELAY,
    CONF_ADMIN,
    CONF_ALL_CLEAR,
    CONF_APPLIANCE_ENTITIES,
    CONF_BASELINE_ENTITIES,
    CONF_CATEGORIES,
    CONF_COOLING_ENTITIES,
    CONF_DAILY_BUDGET,
    CONF_DAILY_RUN_ENTITIES,
    CONF_DETECTORS,
    CONF_DIGEST_TIME,
    CONF_IGNORED_ENTITIES,
    CONF_INCLUDE_ALARMS,
    CONF_INCLUDE_MOTION,
    CONF_INCLUDE_OPENINGS,
    CONF_NOTIFY_SERVICE,
    CONF_OUTDOOR_ENTITY,
    CONF_PERSON,
    CONF_QUIET_END,
    CONF_QUIET_START,
    CONF_SHADOW_MODE,
    CONF_WAIT_TIMES,
    CONF_WEATHER_ENTITY,
    DEFAULT_SHADOW_MODE,
    DEFAULT_WAIT_TIMES,
    EVALUATION_INTERVAL,
    EVENT_FINDING,
    EVENT_NOTIFICATION_ACTION,
    LATER_DELAY,
    NEW_MEMBER_DAYS,
    SAVE_DELAY,
    STATE_CHANGE_COOLDOWN,
    STORAGE_KEY,
    STORAGE_VERSION,
    SUBENTRY_RECIPIENT,
    WEATHER_REFRESH_INTERVAL,
    exclude_option,
    signal_updated,
)
from .core.baseline import (
    BASELINE_LABEL,
    OUTDOOR_LABEL,
    is_outdoor_thermometer,
)
from .core.coverage import (
    GROUPS,
    INCLUDE_LABELS,
    candidates,
    coverage,
    is_member,
    members,
)
from .core.delivery import (
    DEFAULT_DAILY_BUDGET,
    DEFAULT_DIGEST_TIME,
    DEFAULT_QUIET_END,
    DEFAULT_QUIET_START,
    DeliveryRules,
    Recipient,
    digest_for,
    due_pushes,
)
from .core.detectors import DETECTOR_IDS, Detector, build_detectors
from .core.detectors.household import (
    APPLIANCE_LABEL,
    COOLING_LABEL,
    DAILY_RUN_LABEL,
)
from .core.detectors.openings import openings
from .core.engine import Engine
from .core.lifecycle import can_transition, transition
from .core.models import Category, FeedbackKind, Finding, FindingStatus, Severity
from .core.policy import SafetyPolicy
from .core.snapshot import IGNORE_LABEL, EntitySnapshot, HouseSnapshot, exclude_label
from .core.store import FindingStore

_LOGGER = logging.getLogger(__name__)

# Changes in these domains trigger an evaluation within seconds. Numeric
# sensors change all the time (power, energy) and nothing about them is
# urgent, so they are picked up by the evaluation every minute instead.
_INSTANT_PREFIXES = tuple(
    f"{domain}." for domain in WATCHED_DOMAINS if domain != "sensor"
)

type NudoroConfigEntry = ConfigEntry[NudoroRuntime]


def _parse_time(value: Any, default: time) -> time:
    if isinstance(value, time):
        return value
    if isinstance(value, str):
        try:
            return time.fromisoformat(value)
        except ValueError:
            pass
    return default


# States of windows, doors and gates.
_OPEN: Final = frozenset({"on", "open", "opening"})
_CLOSED: Final = frozenset({"off", "closed", "closing"})

# How often Nudoro looks for devices that joined a group.
MEMBER_CHECK_INTERVAL: Final = timedelta(hours=1)


def fixed_waits(options: Mapping[str, Any]) -> set[str]:
    """Return the opening kinds whose wait time was set by hand."""
    return set(options.get(CONF_WAIT_TIMES) or {}) & {"window", "door", "garage"}


def wait_times(options: Mapping[str, Any]) -> dict[str, int]:
    """Return the wait times in minutes, defaults filled in."""
    custom = options.get(CONF_WAIT_TIMES) or {}
    return {
        key: int(custom.get(key, default))
        for key, default in DEFAULT_WAIT_TIMES.items()
    }


# Device lists in the options and the labels they stand for.
_OPTION_LABELS = {
    CONF_DAILY_RUN_ENTITIES: DAILY_RUN_LABEL,
    CONF_APPLIANCE_ENTITIES: APPLIANCE_LABEL,
    CONF_COOLING_ENTITIES: COOLING_LABEL,
    CONF_BASELINE_ENTITIES: BASELINE_LABEL,
    CONF_IGNORED_ENTITIES: IGNORE_LABEL,
}


# Groups that take devices by hand, and the option that lists them.
GROUP_INCLUDE_OPTIONS: Final = {
    "alarms": CONF_INCLUDE_ALARMS,
    "motion": CONF_INCLUDE_MOTION,
    "openings": CONF_INCLUDE_OPENINGS,
    "consumption": CONF_BASELINE_ENTITIES,
    "climate": CONF_BASELINE_ENTITIES,
    "appliances": CONF_APPLIANCE_ENTITIES,
    "cooling": CONF_COOLING_ENTITIES,
    "daily_runs": CONF_DAILY_RUN_ENTITIES,
}


def labels_from_options(options: dict[str, Any]) -> dict[str, frozenset[str]]:
    """Turn the device lists of the options into labels per entity.

    Choosing a device in the options or the panel works exactly like putting
    the label on it, so nobody has to touch labels, YAML or the developer
    tools.
    """
    labels: dict[str, set[str]] = {}
    for key, label in _OPTION_LABELS.items():
        for entity_id in options.get(key) or []:
            labels.setdefault(entity_id, set()).add(label)
    for group, key in GROUP_INCLUDE_OPTIONS.items():
        for entity_id in options.get(key) or []:
            labels.setdefault(entity_id, set()).add(INCLUDE_LABELS[group])
    for group in GROUPS:
        for entity_id in options.get(exclude_option(group)) or []:
            labels.setdefault(entity_id, set()).add(exclude_label(group))
    if outdoor := options.get(CONF_OUTDOOR_ENTITY):
        labels.setdefault(outdoor, set()).add(OUTDOOR_LABEL)
    return {entity_id: frozenset(found) for entity_id, found in labels.items()}


def rules_from_options(options: dict[str, Any]) -> DeliveryRules:
    """Read the delivery settings from the entry's options."""
    return DeliveryRules(
        quiet_start=_parse_time(options.get(CONF_QUIET_START), DEFAULT_QUIET_START),
        quiet_end=_parse_time(options.get(CONF_QUIET_END), DEFAULT_QUIET_END),
        digest_time=_parse_time(options.get(CONF_DIGEST_TIME), DEFAULT_DIGEST_TIME),
        daily_budget=int(options.get(CONF_DAILY_BUDGET, DEFAULT_DAILY_BUDGET)),
    )


class NudoroRuntime:
    """Everything that lives while the config entry is loaded."""

    def __init__(self, hass: HomeAssistant, entry: NudoroConfigEntry) -> None:
        """Set up the runtime from the entry's options. Nothing runs yet."""
        self.hass = hass
        self.entry = entry
        options = dict(entry.options)
        self.shadow_mode: bool = options.get(CONF_SHADOW_MODE, DEFAULT_SHADOW_MODE)
        self.weather_entity: str | None = options.get(CONF_WEATHER_ENTITY)
        self.detectors: list[Detector] = build_detectors(
            options.get(CONF_DETECTORS, DETECTOR_IDS),
            wait_times(options),
            fixed_waits(options),
        )
        self.openings_history = OpeningHistory(hass)
        # Who opened each window, door or gate that is open right now.
        self._opened_by: dict[str, tuple[str, str | None]] = {}
        self.rules = rules_from_options(options)
        self.policy = SafetyPolicy()
        self.store = FindingStore()
        self.engine = Engine(self.store, shadow_mode=self.shadow_mode)
        self.extra_labels = labels_from_options(options)
        self.baseline = BaselineSource(hass, options.get(CONF_OUTDOOR_ENTITY))
        self.channel = PushChannel(hass)
        self.last_run: datetime | None = None
        self.last_digest: datetime | None = None
        self.rain_expected_in: timedelta | None = None
        self._weather_checked_at: datetime | None = None
        self._sent: dict[str, tuple[date, int]] = {}
        # When each device first showed up in each group; None until the
        # first look, so a fresh install does not call everything new.
        self._first_seen: dict[str, dict[str, str]] | None = None
        self._members_checked_at: datetime | None = None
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

    @property
    def baseline_enabled(self) -> bool:
        """Return whether the baseline detector is switched on."""
        return any(detector.id == "baseline" for detector in self.detectors)

    @property
    def recipients(self) -> list[Recipient]:
        """Return the recipients, read fresh from the entry's subentries."""
        recipients: list[Recipient] = []
        for subentry in self.entry.subentries.values():
            if subentry.subentry_type != SUBENTRY_RECIPIENT:
                continue
            data = subentry.data
            service = data.get(CONF_NOTIFY_SERVICE)
            if not service:
                continue
            categories = frozenset(
                Category(value)
                for value in data.get(CONF_CATEGORIES, [])
                if value in Category._value2member_map_
            )
            recipients.append(
                Recipient(
                    id=subentry.subentry_id,
                    name=subentry.title,
                    notify_service=service,
                    admin=bool(data.get(CONF_ADMIN, False)),
                    categories=categories,
                    person_entity=data.get(CONF_PERSON) or None,
                )
            )
        return recipients

    async def async_start(self) -> None:
        """Load stored findings and start watching the home."""
        if (data := await self._storage.async_load()) is not None:
            self.store = FindingStore.from_dict(data)
            self.engine.store = self.store
            self._restore_sent(data.get("sent", {}))
            self._restore_relearn(data.get("relearn", {}))
            if isinstance(seen := data.get("first_seen"), dict):
                self._first_seen = {
                    str(group): {str(k): str(v) for k, v in found.items()}
                    for group, found in seen.items()
                    if isinstance(found, dict)
                }
        hass = self.hass
        self._unsubscribers += [
            async_track_time_interval(
                hass,
                self._async_interval,
                EVALUATION_INTERVAL,
                name="Nudoro evaluation",
            ),
            hass.bus.async_listen(
                EVENT_STATE_CHANGED,
                self._handle_state_changed,
                event_filter=self._is_watched,
            ),
            hass.bus.async_listen(
                EVENT_NOTIFICATION_ACTION, self._async_handle_notification_action
            ),
            async_track_time_change(
                hass,
                self._async_digest_time,
                hour=self.rules.digest_time.hour,
                minute=self.rules.digest_time.minute,
                second=0,
            ),
            async_at_started(hass, self._async_started),
        ]
        if self._learns_openings:
            self._unsubscribers.append(
                async_track_time_change(
                    hass,
                    self._async_open_habits,
                    hour=BASELINE_PROFILE_HOUR,
                    minute=BASELINE_PROFILE_MINUTE + 5,
                    second=0,
                )
            )
        if self.baseline_enabled:
            self._unsubscribers += [
                async_track_time_change(
                    hass,
                    self._async_baseline_recent,
                    minute=BASELINE_RECENT_MINUTE,
                    second=0,
                ),
                async_track_time_change(
                    hass,
                    self._async_baseline_profiles,
                    hour=BASELINE_PROFILE_HOUR,
                    minute=BASELINE_PROFILE_MINUTE,
                    second=0,
                ),
            ]

    async def async_stop(self) -> None:
        """Stop watching and save the findings right away."""
        while self._unsubscribers:
            self._unsubscribers.pop()()
        self._debouncer.async_shutdown()
        await self._storage.async_save(self._data_to_store())

    async def async_evaluate(self) -> None:
        """Take a snapshot of the home, run all detectors and deliver."""
        now = dt_util.utcnow()
        await self._async_refresh_weather(now)
        snapshot = build_snapshot(
            self.hass,
            now,
            self.rain_expected_in,
            self.baseline.readings if self.baseline_enabled else None,
            self.baseline.outdoor_days if self.baseline_enabled else None,
            self.extra_labels,
            open_habits=self.openings_history.habits,
            origins=self._opened_by,
        )
        result = self.engine.run(
            snapshot,
            self.detectors,
            # Until normal values are read, baseline findings stay as they are.
            hold=frozenset({"baseline"})
            if self.baseline.profiled_at is None
            else frozenset(),
        )
        self.last_run = now
        if (
            self._members_checked_at is None
            or now - self._members_checked_at >= MEMBER_CHECK_INTERVAL
        ):
            self._track_members(snapshot, now)
        changed = result.changed
        if result.changed:
            self.store.prune(now)
            for finding in result.new:
                self.hass.bus.async_fire(EVENT_FINDING, _event_data(finding))
                async_dispatcher_send(self.hass, f"{self.signal}_new", finding)
            for finding in result.closed:
                await self._async_resolved(finding, now)
        if not self.shadow_mode:
            changed = await self._async_push_due(now) or changed
        if changed:
            self._save_soon()
        async_dispatcher_send(self.hass, self.signal)

    async def async_send_test_digest(
        self, now: datetime | None = None
    ) -> list[dict[str, Any]]:
        """Send the daily brief now to everyone, even with nothing new.

        This is the panel's button: it shows that messages arrive, also in
        shadow mode. Returns per recipient whether sending worked.
        """
        now = now or dt_util.utcnow()
        findings = self.store.open_findings()
        results: list[dict[str, Any]] = []
        for recipient in self.recipients:
            items = [] if self.shadow_mode else digest_for(findings, recipient, now=now)
            ok = await self.channel.async_digest(
                recipient, items, shadow=self.shadow_mode
            )
            results.append({"name": recipient.name, "ok": ok})
            if ok:
                for finding in items:
                    finding.digested_to = (*finding.digested_to, recipient.id)
                    self._mark_delivered(finding, now)
        if any(result["ok"] for result in results):
            self.async_store_changed()
        return results

    async def async_send_digest(self, now: datetime | None = None) -> int:
        """Send each recipient their daily brief. Return how many were sent.

        Recipients with nothing new get nothing. In shadow mode nothing is
        sent at all.
        """
        now = now or dt_util.utcnow()
        if self.shadow_mode:
            return 0
        sent = 0
        findings = self.store.open_findings()
        for recipient in self.recipients:
            items = digest_for(findings, recipient, now=now)
            if not items:
                continue
            if not await self.channel.async_digest(recipient, items):
                continue
            sent += 1
            for finding in items:
                finding.digested_to = (*finding.digested_to, recipient.id)
                self._mark_delivered(finding, now)
        self.last_digest = now
        if sent:
            self.async_store_changed()
        return sent

    @callback
    def async_store_changed(self) -> None:
        """Save soon and refresh entities after a finding changed."""
        self._save_soon()
        async_dispatcher_send(self.hass, self.signal)

    async def async_answer(
        self, finding: Finding, kind: str, now: datetime | None = None
    ) -> None:
        """Apply an answer from a button, the panel or an action."""
        now = now or dt_util.utcnow()
        if kind in ("HELPFUL", "ANNOYING"):
            self.store.set_feedback(
                finding.uid,
                FeedbackKind.HELPFUL if kind == "HELPFUL" else FeedbackKind.ANNOYING,
                now,
            )
        elif kind == "ACK":
            self.store.acknowledge(finding.uid, now)
            await self.async_clear_notifications(finding)
        elif kind == "LATER":
            await self.async_snooze(finding, now + LATER_DELAY)
            return
        self.async_store_changed()

    async def async_new_normal(
        self, finding: Finding, now: datetime | None = None
    ) -> list[str]:
        """Accept a lasting change: relearn the normal values from now on.

        For a device that got a new job (a smart plug now runs a heater), the
        old history is no longer normal. The finding is acknowledged and the
        sensors learn again, quietly, until a week of new values is there.
        """
        now = now or dt_util.utcnow()
        entity_ids = [
            entity_id
            for entity_id in finding.entity_ids
            if entity_id in self.baseline.readings
        ] or list(finding.entity_ids)
        for entity_id in entity_ids:
            self.baseline.relearn_since[entity_id] = now
        self.store.acknowledge(finding.uid, now)
        await self.async_clear_notifications(finding)
        self.async_store_changed()
        self.hass.async_create_task(
            self._async_baseline_profiles(now), eager_start=False
        )
        return entity_ids

    async def async_snooze(self, finding: Finding, until: datetime) -> None:
        """Hide a finding until ``until``, then remind its recipients again."""
        self.store.snooze(finding.uid, until)
        await self.async_clear_notifications(finding)
        finding.delivered_to = ()
        self.async_store_changed()

    def _snapshot(self, *, keep_all: bool = False) -> HouseSnapshot:
        return build_snapshot(
            self.hass,
            dt_util.utcnow(),
            None,
            extra_labels=self.extra_labels,
            keep_all=keep_all,
        )

    def _track_members(self, snapshot: HouseSnapshot, now: datetime) -> None:
        """Note when devices join a group, so the panel can mark them new."""
        self._members_checked_at = now
        first = self._first_seen is None
        seen = self._first_seen or {}
        changed = first
        for group in GROUPS:
            current = {entity.entity_id for entity, _ in members(snapshot, group)}
            known = seen.setdefault(group, {})
            for entity_id in current - known.keys():
                # "" means: there from the start, not new.
                known[entity_id] = "" if first else now.isoformat()
                changed = True
            for entity_id in known.keys() - current:
                del known[entity_id]
                changed = True
        self._first_seen = seen
        if changed:
            self.async_store_changed()

    def _is_new(self, group: str, entity_id: str, now: datetime) -> bool:
        since = (self._first_seen or {}).get(group, {}).get(entity_id)
        if not since or (when := dt_util.parse_datetime(since)) is None:
            return False
        return now - when < timedelta(days=NEW_MEMBER_DAYS)

    def new_members(self, now: datetime | None = None) -> list[dict[str, Any]]:
        """Return the devices Nudoro sorted in by itself in the last days."""
        now = now or dt_util.utcnow()
        found: dict[str, dict[str, Any]] = {}
        for group in GROUPS:
            for entity_id, since in (self._first_seen or {}).get(group, {}).items():
                if not self._is_new(group, entity_id, now):
                    continue
                state = self.hass.states.get(entity_id)
                item = found.setdefault(
                    entity_id,
                    {
                        "entity_id": entity_id,
                        "name": state.name if state else entity_id,
                        "groups": [],
                        "since": since,
                    },
                )
                item["groups"].append(group)
                item["since"] = min(item["since"], since)
        return sorted(found.values(), key=lambda item: item["since"], reverse=True)

    def group_details(self, group: str) -> dict[str, Any]:
        """Return every device in a group with its room, plus what can change."""
        now = dt_util.utcnow()
        snapshot = self._snapshot(keep_all=True)
        self._track_members(snapshot, now)
        options = self.entry.options
        added = set(options.get(GROUP_INCLUDE_OPTIONS.get(group, ""), None) or [])
        removed = list(options.get(exclude_option(group)) or [])

        def describe(entity_id: str, entity: EntitySnapshot | None) -> dict[str, Any]:
            state = self.hass.states.get(entity_id)
            return {
                "entity_id": entity_id,
                "name": entity.display_name
                if entity
                else (state.name if state else entity_id),
                "area": entity.area if entity else None,
            }

        found = [
            {
                **describe(entity.entity_id, entity),
                "detail": detail,
                "added": entity.entity_id in added,
                "new": self._is_new(group, entity.entity_id, now),
                "available": entity.available,
            }
            for entity, detail in members(snapshot, group)
        ]
        if group == "openings":
            for item in found:
                item["learned"] = self.openings_history.describe(item["entity_id"])
        found.sort(
            key=lambda item: ((item["area"] or "~").lower(), item["name"].lower())
        )
        options_to_add = candidates(snapshot, group)
        return {
            "group": group,
            "members": found,
            "removed": [
                describe(entity_id, snapshot.get(entity_id)) for entity_id in removed
            ],
            "candidates": None
            if options_to_add is None
            else sorted(
                (
                    {**describe(entity.entity_id, entity), "suggested": suggested}
                    for entity, suggested in options_to_add
                ),
                key=lambda item: (not item["suggested"], item["name"].lower()),
            ),
            "wait_times": wait_times(options) if group == "openings" else None,
            "fixed_waits": sorted(fixed_waits(options))
            if group == "openings"
            else None,
        }

    def change_group(self, group: str, entity_id: str, action: str) -> None:
        """Take a device out of a group, put it back, or add it by hand."""
        options = dict(self.entry.options)
        exclude_key = exclude_option(group)
        include_key = GROUP_INCLUDE_OPTIONS.get(group)
        excluded = list(options.get(exclude_key) or [])
        included = list(options.get(include_key) or []) if include_key else []
        if action == "remove":
            if entity_id in included:
                included.remove(entity_id)
            # Still recognised by itself? Then take it out for good.
            snapshot = self._snapshot(keep_all=True)
            if (entity := snapshot.get(entity_id)) is not None:
                labels = set(entity.labels)
                if include_key and not any(
                    entity_id in (options.get(key) or [])
                    for g, key in GROUP_INCLUDE_OPTIONS.items()
                    if key == include_key and g != group
                ):
                    labels.discard(INCLUDE_LABELS[group])
                if is_member(
                    snapshot, group, replace(entity, labels=frozenset(labels))
                ):
                    excluded.append(entity_id)
        elif action == "restore":
            excluded = [e for e in excluded if e != entity_id]
        elif action == "add":
            excluded = [e for e in excluded if e != entity_id]
            snapshot = self._snapshot(keep_all=True)
            entity = snapshot.get(entity_id)
            if include_key and (
                entity is None
                or not is_member(
                    snapshot,
                    group,
                    replace(entity, labels=entity.labels - {exclude_label(group)}),
                )
            ):
                included.append(entity_id)
        changes: dict[str, Any] = {exclude_key: sorted(set(excluded))}
        if include_key:
            changes[include_key] = sorted(set(included))
        self.set_options(changes, reload=False)
        if group in ("consumption", "climate"):
            self.hass.async_create_task(
                self._async_baseline_profiles(dt_util.utcnow()), eager_start=False
            )

    def set_wait_times(self, waits: Mapping[str, int | None]) -> None:
        """Change how long things may stay open before Nudoro says so.

        A number fixes the time for windows, doors or gates; None lets
        Nudoro learn it again. The heating window time is always a number.
        """
        custom = dict(self.entry.options.get(CONF_WAIT_TIMES) or {})
        for kind, minutes in waits.items():
            if minutes is None or (
                kind == "heating_window" and minutes == DEFAULT_WAIT_TIMES[kind]
            ):
                custom.pop(kind, None)
            else:
                custom[kind] = int(minutes)
        self.set_options({CONF_WAIT_TIMES: custom}, reload=False)

    def set_options(self, changes: dict[str, Any], *, reload: bool) -> None:
        """Change options from the panel.

        Device lists and wait times apply at once; everything else reloads
        the entry.
        """
        options = dict(self.entry.options)
        for key, value in changes.items():
            if value in (None, [], "", {}):
                options.pop(key, None)
            else:
                options[key] = value
        self.hass.config_entries.async_update_entry(self.entry, options=options)
        if reload:
            self.hass.config_entries.async_schedule_reload(self.entry.entry_id)
            return
        self.extra_labels = labels_from_options(options)
        waits = wait_times(options)
        fresh = {
            detector.id: detector
            for detector in build_detectors(
                ("open_too_long", "heating_window"), waits, fixed_waits(options)
            )
        }
        self.detectors = [fresh.get(d.id, d) for d in self.detectors]
        self._debouncer.async_schedule_call()

    def coverage(self) -> dict[str, Any]:
        """Return what Nudoro watches in this home on its own."""
        snapshot = self._snapshot()
        result = coverage(snapshot)
        result["new"] = self.new_members()
        outdoor = self.baseline.configured_outdoor or self.baseline.outdoor_entity
        if outdoor is None and (candidates := self.outdoor_candidates()):
            outdoor = candidates[0]["entity_id"] if candidates[0]["suggested"] else None
        result["outdoor"] = (
            None
            if outdoor is None
            else (state.name if (state := self.hass.states.get(outdoor)) else outdoor)
        )
        result["outdoor_entity"] = outdoor
        result["outdoor_confirmed"] = self.baseline.configured_outdoor is not None
        result["outdoor_candidates"] = self.outdoor_candidates()
        result["ignored"] = sorted(
            entity_id
            for entity_id, labels in self.extra_labels.items()
            if IGNORE_LABEL in labels
        )
        result["weather_sensitive"] = [
            state.name if (state := self.hass.states.get(entity_id)) else entity_id
            for entity_id in self.baseline.status()["weather_sensitive"]
        ]
        return result

    def outdoor_candidates(self) -> list[dict[str, Any]]:
        """Return temperature sensors that could be the outdoor thermometer.

        The ones that look like it come first and are marked as suggested.
        """
        snapshot = build_snapshot(self.hass, dt_util.utcnow(), None)
        candidates = [
            {
                "entity_id": entity.entity_id,
                "name": entity.display_name,
                "suggested": is_outdoor_thermometer(entity),
            }
            for entity in snapshot.entities
            if entity.domain == "sensor"
            and entity.device_class == "temperature"
            and entity.state_class == "measurement"
        ]
        candidates.sort(key=lambda item: (not item["suggested"], item["name"].lower()))
        return candidates

    def recipients_info(self) -> dict[str, Any]:
        """Return recipients and what can be chosen for a new one."""
        return {
            "recipients": [
                {
                    "id": recipient.id,
                    "name": recipient.name,
                    "target": recipient.notify_service,
                    "admin": recipient.admin,
                    "categories": sorted(c.value for c in recipient.categories),
                    "person": recipient.person_entity,
                }
                for recipient in self.recipients
            ],
            "targets": notify_targets(self.hass),
            "persons": [
                {"entity_id": state.entity_id, "name": state.name}
                for state in self.hass.states.async_all("person")
            ],
            "categories": [category.value for category in Category],
        }

    def save_recipient(
        self,
        *,
        recipient_id: str | None,
        name: str,
        target: str,
        admin: bool,
        categories: list[str],
        person: str | None,
    ) -> str:
        """Add or change a recipient (a config subentry). Return its ID."""
        data: dict[str, Any] = {
            CONF_NOTIFY_SERVICE: target,
            CONF_ADMIN: admin,
            CONF_CATEGORIES: [
                c for c in categories if c in Category._value2member_map_
            ],
        }
        if person:
            data[CONF_PERSON] = person
        entries = self.hass.config_entries
        if recipient_id and (subentry := self.entry.subentries.get(recipient_id)):
            entries.async_update_subentry(self.entry, subentry, data=data, title=name)
            return recipient_id
        subentry = ConfigSubentry(
            data=MappingProxyType(data),
            subentry_type=SUBENTRY_RECIPIENT,
            title=name,
            unique_id=None,
        )
        entries.async_add_subentry(self.entry, subentry)
        return subentry.subentry_id

    def remove_recipient(self, recipient_id: str) -> bool:
        """Remove a recipient. Return whether it existed."""
        if recipient_id not in self.entry.subentries:
            return False
        self.hass.config_entries.async_remove_subentry(self.entry, recipient_id)
        return True

    def set_option(self, key: str, value: Any) -> None:
        """Change one option from the panel; the entry reloads."""
        options = dict(self.entry.options)
        if value in (None, [], ""):
            options.pop(key, None)
        else:
            options[key] = value
        self.hass.config_entries.async_update_entry(self.entry, options=options)
        self.hass.config_entries.async_schedule_reload(self.entry.entry_id)

    def delivery_status(self) -> dict[str, Any]:
        """Return a summary for the panel and diagnostics."""
        today = dt_util.now().date()
        return {
            "shadow_mode": self.shadow_mode,
            "all_clear": self.all_clear,
            "recipients": [
                {
                    "id": recipient.id,
                    "name": recipient.name,
                    "notify_service": recipient.notify_service,
                    "admin": recipient.admin,
                    "categories": sorted(c.value for c in recipient.categories),
                    "person": recipient.person_entity,
                    "sent_today": self._sent_today(recipient.id, today),
                }
                for recipient in self.recipients
            ],
            "quiet_start": self.rules.quiet_start.isoformat("minutes"),
            "quiet_end": self.rules.quiet_end.isoformat("minutes"),
            "digest_time": self.rules.digest_time.isoformat("minutes"),
            "daily_budget": self.rules.daily_budget,
            "last_digest": None
            if self.last_digest is None
            else self.last_digest.isoformat(),
        }

    async def _async_push_due(self, now: datetime) -> bool:
        recipients = self.recipients
        if not recipients:
            return False
        local_now = dt_util.as_local(now)
        today = local_now.date()
        home = {
            recipient.person_entity: (
                (state := self.hass.states.get(recipient.person_entity)) is None
                or state.state == "home"
            )
            for recipient in recipients
            if recipient.person_entity
        }
        pushes = due_pushes(
            self.store.open_findings(),
            recipients,
            self.rules,
            now=now,
            local_now=local_now,
            home=home,
            sent_today={r.id: self._sent_today(r.id, today) for r in recipients},
        )
        for push in pushes:
            if not await self.channel.async_push(push.recipient, push.finding):
                continue
            push.finding.delivered_to = (*push.finding.delivered_to, push.recipient.id)
            self._mark_delivered(push.finding, now)
            self._sent[push.recipient.id] = (
                today,
                self._sent_today(push.recipient.id, today) + 1,
            )
        return bool(pushes)

    def _mark_delivered(self, finding: Finding, now: datetime) -> None:
        if finding.delivered_at is None:
            finding.delivered_at = now
        if can_transition(finding.status, FindingStatus.DELIVERED):
            transition(finding, FindingStatus.DELIVERED, at=now)

    async def _async_resolved(self, finding: Finding, now: datetime) -> None:
        """A pushed finding cleared up by itself: say so, or just take it back.

        Acknowledged findings were taken back already. In quiet hours the push
        is simply removed, except for critical alarms: their all-clear always
        comes.
        """
        if not finding.delivered_to or finding.acknowledged_at is not None:
            return
        quiet = self.rules.is_quiet(dt_util.as_local(now).time())
        if not self.all_clear or (quiet and finding.severity is not Severity.CRITICAL):
            await self.async_clear_notifications(finding)
            return
        by_id = {recipient.id: recipient for recipient in self.recipients}
        for recipient_id in finding.delivered_to:
            if (recipient := by_id.get(recipient_id)) is not None:
                await self.channel.async_resolved(recipient, finding)

    @property
    def all_clear(self) -> bool:
        """Return whether resolved pushes are replaced with an all-clear."""
        return bool(self.entry.options.get(CONF_ALL_CLEAR, True))

    async def async_clear_notifications(self, finding: Finding) -> None:
        """Remove a finding's pushes from every phone it went to."""
        if not finding.delivered_to:
            return
        by_id = {recipient.id: recipient for recipient in self.recipients}
        for recipient_id in finding.delivered_to:
            if (recipient := by_id.get(recipient_id)) is not None:
                await self.channel.async_clear(recipient, finding)

    def _sent_today(self, recipient_id: str, today: date) -> int:
        day, count = self._sent.get(recipient_id, (today, 0))
        return count if day == today else 0

    def _restore_sent(self, data: Any) -> None:
        if not isinstance(data, dict):
            return
        for recipient_id, value in data.items():
            try:
                self._sent[recipient_id] = (date.fromisoformat(value[0]), int(value[1]))
            except (TypeError, ValueError, IndexError):
                continue

    def _restore_relearn(self, data: Any) -> None:
        if not isinstance(data, dict):
            return
        for entity_id, value in data.items():
            if (since := dt_util.parse_datetime(str(value))) is not None:
                self.baseline.relearn_since[entity_id] = since

    def _data_to_store(self) -> dict[str, Any]:
        data = self.store.to_dict()
        if self._first_seen is not None:
            data["first_seen"] = self._first_seen
        data["relearn"] = {
            entity_id: since.isoformat()
            for entity_id, since in self.baseline.relearn_since.items()
        }
        data["sent"] = {
            recipient_id: [day.isoformat(), count]
            for recipient_id, (day, count) in self._sent.items()
        }
        return data

    def _save_soon(self) -> None:
        self._storage.async_delay_save(self._data_to_store, SAVE_DELAY)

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
        if self._learns_openings:
            self._unsubscribers.append(
                async_call_later(
                    self.hass, BASELINE_STARTUP_DELAY, self._async_open_habits
                )
            )
        if self.baseline_enabled:
            self._unsubscribers.append(
                async_call_later(
                    self.hass,
                    BASELINE_STARTUP_DELAY,
                    self._async_baseline_profiles,
                )
            )

    @property
    def _learns_openings(self) -> bool:
        return any(detector.id == "open_too_long" for detector in self.detectors)

    async def _async_open_habits(self, _now: datetime) -> None:
        """Learn how long each window and door usually stays open."""
        now = dt_util.utcnow()
        snapshot = self._snapshot()
        entity_ids = [entity.entity_id for entity, _ in openings(snapshot)]
        await self.openings_history.async_refresh(entity_ids, now)
        await self.async_evaluate()

    async def _async_baseline_profiles(self, _now: datetime) -> None:
        now = dt_util.utcnow()
        snapshot = build_snapshot(self.hass, now, None, extra_labels=self.extra_labels)
        await self.baseline.async_refresh_profiles(snapshot, now)
        await self.async_evaluate()

    async def _async_baseline_recent(self, _now: datetime) -> None:
        await self.baseline.async_refresh_recent(dt_util.utcnow())
        await self.async_evaluate()

    async def _async_digest_time(self, _now: datetime) -> None:
        await self.async_send_digest()

    async def _async_interval(self, _now: datetime) -> None:
        await self.async_evaluate()

    async def _async_handle_notification_action(self, event: Event) -> None:
        parsed = parse_action(event.data.get("action"))
        if parsed is None:
            return
        kind, token = parsed
        if (finding := self.store.find_by_token(token)) is None:
            _LOGGER.debug("Button %s for an unknown finding", kind)
            return
        await self.async_answer(finding, kind)

    @callback
    def _is_watched(self, event_data: EventStateChangedData) -> bool:
        if not event_data["entity_id"].startswith(_INSTANT_PREFIXES):
            return False
        old, new = event_data["old_state"], event_data["new_state"]
        # Attribute-only updates change nothing a detector looks at.
        return old is None or new is None or old.state != new.state

    @callback
    def _handle_state_changed(self, event: Event[EventStateChangedData]) -> None:
        new, old = event.data["new_state"], event.data["old_state"]
        entity_id = event.data["entity_id"]
        if entity_id.startswith(("binary_sensor.", "cover.")):
            if new is None or new.state in _CLOSED:
                self._opened_by.pop(entity_id, None)
            elif new.state in _OPEN and (old is None or old.state not in _OPEN):
                # Remember who opened it: later updates come from the device.
                self._opened_by[entity_id] = OriginLookup(self.hass)(new)
        self._debouncer.async_schedule_call()


def _event_data(finding: Finding) -> dict[str, Any]:
    return {
        "finding_id": finding.uid,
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
