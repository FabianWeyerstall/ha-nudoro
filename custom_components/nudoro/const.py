"""Constants for the Nudoro integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

from homeassistant.const import Platform

DOMAIN: Final = "nudoro"
PLATFORMS: Final = [Platform.BUTTON, Platform.EVENT, Platform.SENSOR, Platform.SWITCH]

CONF_SHADOW_MODE: Final = "shadow_mode"
# Replace a push with "all clear" when the finding resolves by itself.
CONF_ALL_CLEAR: Final = "all_clear"
CONF_DETECTORS: Final = "detectors"
CONF_WEATHER_ENTITY: Final = "weather_entity"
DEFAULT_SHADOW_MODE: Final = True

# Delivery settings, shared by all recipients.
CONF_DIGEST_TIME: Final = "digest_time"
CONF_QUIET_START: Final = "quiet_start"
CONF_QUIET_END: Final = "quiet_end"
CONF_DAILY_BUDGET: Final = "daily_budget"

# Devices Nudoro should treat in a special way, chosen in the options instead
# of labels. Each list works exactly like the matching label.
CONF_OUTDOOR_ENTITY: Final = "outdoor_entity"
CONF_DAILY_RUN_ENTITIES: Final = "daily_run_entities"
CONF_APPLIANCE_ENTITIES: Final = "appliance_entities"
CONF_COOLING_ENTITIES: Final = "cooling_entities"
CONF_BASELINE_ENTITIES: Final = "baseline_entities"
CONF_IGNORED_ENTITIES: Final = "ignored_entities"
# Devices added by hand to groups Nudoro fills on its own (set in the panel).
CONF_INCLUDE_ALARMS: Final = "include_alarms"
CONF_INCLUDE_MOTION: Final = "include_motion"
CONF_INCLUDE_OPENINGS: Final = "include_openings"
# How long something may stay open before Nudoro says so, in minutes.
CONF_WAIT_TIMES: Final = "wait_times"
DEFAULT_WAIT_TIMES: Final = {
    "window": 120,
    "door": 15,
    "garage": 15,
    "heating_window": 10,
}
# Devices Nudoro found in the last days are marked as new in the panel.
NEW_MEMBER_DAYS: Final = 7


def exclude_option(group: str) -> str:
    """Return the option that lists devices taken out of one group."""
    return f"exclude_{group}"


# Sections of the options form.
SECTION_DELIVERY: Final = "delivery"
SECTION_DEVICES: Final = "devices"

# Recipients are config subentries of this type.
SUBENTRY_RECIPIENT: Final = "recipient"
CONF_NOTIFY_SERVICE: Final = "notify_service"
CONF_PERSON: Final = "person"
CONF_ADMIN: Final = "admin"
CONF_CATEGORIES: Final = "categories"

STORAGE_KEY: Final = f"{DOMAIN}.findings"
STORAGE_VERSION: Final = 1
SAVE_DELAY: Final = 10  # seconds

EVALUATION_INTERVAL: Final = timedelta(minutes=1)
WEATHER_REFRESH_INTERVAL: Final = timedelta(minutes=15)
STATE_CHANGE_COOLDOWN: Final = 2.0  # seconds

# Long-term statistics: recent hours are read a few minutes after each full
# hour, profiles are rebuilt once a night and shortly after start.
BASELINE_RECENT_MINUTE: Final = 7
BASELINE_PROFILE_HOUR: Final = 3
BASELINE_PROFILE_MINUTE: Final = 17
BASELINE_STARTUP_DELAY: Final = timedelta(seconds=90)

# "Later" on a notification hides the finding for this long, then reminds.
LATER_DELAY: Final = timedelta(hours=1)
EVENT_NOTIFICATION_ACTION: Final = "mobile_app_notification_action"

# Fired on the event bus for every new finding, for users' own automations.
EVENT_FINDING: Final = f"{DOMAIN}_finding"


def signal_updated(entry_id: str) -> str:
    """Return the dispatcher signal sent after each evaluation."""
    return f"{DOMAIN}_updated_{entry_id}"
