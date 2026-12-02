"""WebSocket commands behind the Nudoro panel. Admins only."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from typing import Any, Final

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.util import dt as dt_util
import voluptuous as vol

from .adapters.targets import normalize_target
from .const import (
    CONF_ALL_CLEAR,
    CONF_IGNORED_ENTITIES,
    CONF_OUTDOOR_ENTITY,
    CONF_SHADOW_MODE,
    DEFAULT_WAIT_TIMES,
    DOMAIN,
)
from .core.coverage import GROUPS
from .core.detectors import DETECTOR_IDS
from .core.models import FeedbackKind, Finding
from .core.report import (
    detector_stats,
    finding_details,
    recent_findings,
    visible_open_findings,
)
from .core.scoring import DEFAULT_THRESHOLDS
from .runtime import NudoroRuntime, fixed_waits, wait_times

MAX_LOG_ENTRIES: Final = 200

MAX_SNOOZE_MINUTES: Final = 7 * 24 * 60

_RATINGS: Final = {
    kind.value: kind for kind in (FeedbackKind.HELPFUL, FeedbackKind.ANNOYING)
}
_REGISTERED: Final = f"{DOMAIN}_websocket_registered"


@callback
def async_register_websocket_commands(hass: HomeAssistant) -> None:
    """Register the commands once per Home Assistant run."""
    if hass.data.get(_REGISTERED):
        return
    for handler in (
        ws_overview,
        ws_feedback,
        ws_acknowledge,
        ws_snooze,
        ws_restore,
        ws_send_digest,
        ws_set_outdoor,
        ws_ignore,
        ws_group,
        ws_group_change,
        ws_set_wait_times,
        ws_recipients,
        ws_save_recipient,
        ws_remove_recipient,
        ws_new_normal,
        ws_set_shadow,
        ws_set_all_clear,
        ws_acknowledge_many,
        ws_snooze_many,
    ):
        websocket_api.async_register_command(hass, handler)
    hass.data[_REGISTERED] = True


def _runtime(hass: HomeAssistant) -> NudoroRuntime | None:
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    return entries[0].runtime_data if entries else None


def build_overview(runtime: NudoroRuntime) -> dict[str, Any]:
    """Return everything the panel shows."""
    now = dt_util.utcnow()
    store = runtime.store
    stats = detector_stats(store, now)
    enabled = {detector.id for detector in runtime.detectors}
    empty = {"total": 0, "open": 0, "helpful": 0, "annoying": 0, "unrated": 0}
    rain = runtime.rain_expected_in
    return {
        "entry_id": runtime.entry.entry_id,
        "shadow_mode": runtime.shadow_mode,
        "weather_entity": runtime.weather_entity,
        "rain_expected_in_minutes": None
        if rain is None
        else round(rain.total_seconds() / 60),
        "last_run": None if runtime.last_run is None else runtime.last_run.isoformat(),
        "now": now.isoformat(),
        "detectors": [
            {"id": detector_id, "enabled": detector_id in enabled}
            | stats.get(detector_id, empty)
            for detector_id in DETECTOR_IDS
        ],
        "open": [finding_details(f) for f in visible_open_findings(store, now)],
        "hidden": [
            finding_details(f) for f in store.open_findings() if f.is_hidden(now)
        ],
        "log": [
            finding_details(f) for f in recent_findings(store, now)[:MAX_LOG_ENTRIES]
        ],
        "baseline": runtime.baseline.status(),
        "coverage": runtime.coverage(),
        "thresholds": {
            tier: round(100 * getattr(DEFAULT_THRESHOLDS, tier))
            for tier in ("immediate", "next_moment", "digest", "pull_only")
        },
        "delivery": runtime.delivery_status(),
    }


def _act(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
    action: Callable[[NudoroRuntime, str], Finding],
    *,
    clear: bool = False,
) -> None:
    """Run an action on one finding and answer with the updated finding."""
    if (runtime := _runtime(hass)) is None:
        connection.send_error(msg["id"], "not_loaded", "Nudoro is not set up")
        return
    try:
        finding = action(runtime, msg["finding_id"])
    except KeyError:
        connection.send_error(msg["id"], "not_found", "Finding not found")
        return
    runtime.async_store_changed()
    if clear:
        hass.async_create_task(runtime.async_clear_notifications(finding))
    connection.send_result(msg["id"], finding_details(finding))


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): "nudoro/overview"})
@callback
def ws_overview(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Return the panel's overview."""
    if (runtime := _runtime(hass)) is None:
        connection.send_error(msg["id"], "not_loaded", "Nudoro is not set up")
        return
    connection.send_result(msg["id"], build_overview(runtime))


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "nudoro/feedback",
        vol.Required("finding_id"): str,
        vol.Required("feedback"): vol.Any(None, vol.In(list(_RATINGS))),
    }
)
@callback
def ws_feedback(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Rate a finding as helpful or annoying, or clear the rating."""
    rating = None if msg["feedback"] is None else _RATINGS[msg["feedback"]]
    _act(
        hass,
        connection,
        msg,
        lambda runtime, uid: runtime.store.set_feedback(uid, rating, dt_util.utcnow()),
    )


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): "nudoro/acknowledge", vol.Required("finding_id"): str}
)
@callback
def ws_acknowledge(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Hide a finding until its situation ends."""
    _act(
        hass,
        connection,
        msg,
        lambda runtime, uid: runtime.store.acknowledge(uid, dt_util.utcnow()),
        clear=True,
    )


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "nudoro/snooze",
        vol.Required("finding_id"): str,
        vol.Optional("minutes", default=60): vol.All(
            int, vol.Range(min=1, max=MAX_SNOOZE_MINUTES)
        ),
    }
)
@websocket_api.async_response
async def ws_snooze(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Hide a finding for a while; its recipients are reminded afterwards."""
    if (runtime := _runtime(hass)) is None:
        connection.send_error(msg["id"], "not_loaded", "Nudoro is not set up")
        return
    if (finding := runtime.store.find(msg["finding_id"])) is None:
        connection.send_error(msg["id"], "not_found", "Finding not found")
        return
    await runtime.async_snooze(
        finding, dt_util.utcnow() + timedelta(minutes=msg["minutes"])
    )
    connection.send_result(msg["id"], finding_details(finding))


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): "nudoro/restore", vol.Required("finding_id"): str}
)
@callback
def ws_restore(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Show an acknowledged or snoozed finding again."""
    _act(hass, connection, msg, lambda runtime, uid: runtime.store.restore(uid))


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): "nudoro/send_digest"})
@websocket_api.async_response
async def ws_send_digest(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Send the daily brief now. Answers with the number of briefs sent."""
    if (runtime := _runtime(hass)) is None:
        connection.send_error(msg["id"], "not_loaded", "Nudoro is not set up")
        return
    results = await runtime.async_send_test_digest()
    connection.send_result(
        msg["id"],
        {"sent": sum(1 for result in results if result["ok"]), "results": results},
    )


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "nudoro/set_outdoor",
        vol.Optional("entity_id"): vol.Any(str, None),
    }
)
@callback
def ws_set_outdoor(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Confirm or change the outdoor thermometer (None: back to the suggestion)."""
    if (runtime := _runtime(hass)) is None:
        connection.send_error(msg["id"], "not_loaded", "Nudoro is not set up")
        return
    entity_id = msg.get("entity_id")
    if entity_id is not None and hass.states.get(entity_id) is None:
        connection.send_error(msg["id"], "not_found", "Entity not found")
        return
    runtime.set_option(CONF_OUTDOOR_ENTITY, entity_id)
    connection.send_result(msg["id"], {"outdoor_entity": entity_id})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "nudoro/ignore",
        vol.Required("entity_id"): str,
        vol.Optional("ignore", default=True): bool,
    }
)
@callback
def ws_ignore(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Never look at an entity again, or look at it again."""
    if (runtime := _runtime(hass)) is None:
        connection.send_error(msg["id"], "not_loaded", "Nudoro is not set up")
        return
    ignored = set(runtime.entry.options.get(CONF_IGNORED_ENTITIES) or [])
    if msg["ignore"]:
        ignored.add(msg["entity_id"])
    else:
        ignored.discard(msg["entity_id"])
    runtime.set_option(CONF_IGNORED_ENTITIES, sorted(ignored))
    connection.send_result(msg["id"], {"ignored": sorted(ignored)})


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): "nudoro/recipients"})
@callback
def ws_recipients(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Return the recipients and the phones, persons and categories to choose."""
    if (runtime := _runtime(hass)) is None:
        connection.send_error(msg["id"], "not_loaded", "Nudoro is not set up")
        return
    connection.send_result(msg["id"], runtime.recipients_info())


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "nudoro/save_recipient",
        vol.Optional("recipient_id"): vol.Any(str, None),
        vol.Required("name"): vol.All(str, vol.Length(min=1, max=64)),
        vol.Required("target"): str,
        vol.Optional("admin", default=False): bool,
        vol.Optional("categories", default=[]): [str],
        vol.Optional("person"): vol.Any(str, None),
    }
)
@callback
def ws_save_recipient(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Add or change a recipient. Takes effect at once, no reload."""
    if (runtime := _runtime(hass)) is None:
        connection.send_error(msg["id"], "not_loaded", "Nudoro is not set up")
        return
    target = normalize_target(hass, msg["target"])
    if target is None:
        connection.send_error(
            msg["id"], "unknown_target", "Notification target not found"
        )
        return
    recipient_id = runtime.save_recipient(
        recipient_id=msg.get("recipient_id"),
        name=msg["name"].strip(),
        target=target,
        admin=msg["admin"],
        categories=msg["categories"],
        person=msg.get("person"),
    )
    runtime.async_store_changed()
    connection.send_result(msg["id"], {"recipient_id": recipient_id})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): "nudoro/remove_recipient", vol.Required("recipient_id"): str}
)
@callback
def ws_remove_recipient(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Remove a recipient."""
    if (runtime := _runtime(hass)) is None:
        connection.send_error(msg["id"], "not_loaded", "Nudoro is not set up")
        return
    if not runtime.remove_recipient(msg["recipient_id"]):
        connection.send_error(msg["id"], "not_found", "Recipient not found")
        return
    runtime.async_store_changed()
    connection.send_result(msg["id"], {"removed": msg["recipient_id"]})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): "nudoro/new_normal", vol.Required("finding_id"): str}
)
@websocket_api.async_response
async def ws_new_normal(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Accept a lasting change and relearn the normal values."""
    if (runtime := _runtime(hass)) is None:
        connection.send_error(msg["id"], "not_loaded", "Nudoro is not set up")
        return
    if (finding := runtime.store.find(msg["finding_id"])) is None:
        connection.send_error(msg["id"], "not_found", "Finding not found")
        return
    entity_ids = await runtime.async_new_normal(finding)
    connection.send_result(msg["id"], {"relearning": entity_ids})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): "nudoro/set_shadow", vol.Required("enabled"): bool}
)
@callback
def ws_set_shadow(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Switch shadow mode on or off; off means real notifications."""
    if (runtime := _runtime(hass)) is None:
        connection.send_error(msg["id"], "not_loaded", "Nudoro is not set up")
        return
    if runtime.shadow_mode != msg["enabled"]:
        runtime.set_option(CONF_SHADOW_MODE, msg["enabled"])
    connection.send_result(msg["id"], {"shadow_mode": msg["enabled"]})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): "nudoro/group", vol.Required("group"): vol.In(GROUPS)}
)
@callback
def ws_group(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Return every device of one group with its room."""
    if (runtime := _runtime(hass)) is None:
        connection.send_error(msg["id"], "not_loaded", "Nudoro is not set up")
        return
    connection.send_result(msg["id"], runtime.group_details(msg["group"]))


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "nudoro/group_change",
        vol.Required("group"): vol.In(GROUPS),
        vol.Required("entity_id"): str,
        vol.Required("action"): vol.In(("remove", "restore", "add")),
    }
)
@callback
def ws_group_change(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Take a device out of a group, put it back, or add it. Applies at once."""
    if (runtime := _runtime(hass)) is None:
        connection.send_error(msg["id"], "not_loaded", "Nudoro is not set up")
        return
    if msg["action"] == "add" and hass.states.get(msg["entity_id"]) is None:
        connection.send_error(msg["id"], "not_found", "Entity not found")
        return
    runtime.change_group(msg["group"], msg["entity_id"], msg["action"])
    connection.send_result(msg["id"], runtime.group_details(msg["group"]))


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "nudoro/set_wait_times",
        **{
            # None: learn it (windows, doors, gates) or use the default.
            vol.Optional(key): vol.Any(
                None, vol.All(int, vol.Range(min=1, max=24 * 60))
            )
            for key in DEFAULT_WAIT_TIMES
        },
    }
)
@callback
def ws_set_wait_times(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Fix or free how long windows, doors and gates may stay open. Applies at once."""
    if (runtime := _runtime(hass)) is None:
        connection.send_error(msg["id"], "not_loaded", "Nudoro is not set up")
        return
    runtime.set_wait_times({key: msg[key] for key in DEFAULT_WAIT_TIMES if key in msg})
    options = runtime.entry.options
    connection.send_result(
        msg["id"],
        {
            "wait_times": wait_times(options),
            "fixed_waits": sorted(fixed_waits(options)),
        },
    )


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): "nudoro/set_all_clear", vol.Required("enabled"): bool}
)
@callback
def ws_set_all_clear(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Switch the all-clear message on or off. Applies at once."""
    if (runtime := _runtime(hass)) is None:
        connection.send_error(msg["id"], "not_loaded", "Nudoro is not set up")
        return
    runtime.set_options({CONF_ALL_CLEAR: msg["enabled"]}, reload=False)
    connection.send_result(msg["id"], {"all_clear": msg["enabled"]})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "nudoro/acknowledge_many",
        vol.Required("finding_ids"): [str],
    }
)
@callback
def ws_acknowledge_many(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Acknowledge a whole group of findings, such as every silent device."""
    if (runtime := _runtime(hass)) is None:
        connection.send_error(msg["id"], "not_loaded", "Nudoro is not set up")
        return
    now = dt_util.utcnow()
    done: list[str] = []
    for uid in msg["finding_ids"]:
        try:
            finding = runtime.store.acknowledge(uid, now)
        except KeyError:
            continue
        done.append(uid)
        hass.async_create_task(runtime.async_clear_notifications(finding))
    runtime.async_store_changed()
    connection.send_result(msg["id"], {"acknowledged": done})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "nudoro/snooze_many",
        vol.Required("finding_ids"): [str],
        vol.Optional("minutes", default=60): vol.All(
            int, vol.Range(min=1, max=MAX_SNOOZE_MINUTES)
        ),
    }
)
@websocket_api.async_response
async def ws_snooze_many(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Put a whole group of findings aside for a while."""
    if (runtime := _runtime(hass)) is None:
        connection.send_error(msg["id"], "not_loaded", "Nudoro is not set up")
        return
    until = dt_util.utcnow() + timedelta(minutes=msg["minutes"])
    done: list[str] = []
    for uid in msg["finding_ids"]:
        if (finding := runtime.store.find(uid)) is not None:
            await runtime.async_snooze(finding, until)
            done.append(uid)
    connection.send_result(msg["id"], {"snoozed": done})
