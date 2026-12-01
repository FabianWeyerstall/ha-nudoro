"""Config flow for Nudoro: setup, options and recipients."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
    OptionsFlowWithReload,
    SubentryFlowResult,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TimeSelector,
)
import voluptuous as vol

from .adapters.targets import normalize_target, notify_targets
from .const import (
    CONF_ADMIN,
    CONF_APPLIANCE_ENTITIES,
    CONF_BASELINE_ENTITIES,
    CONF_CATEGORIES,
    CONF_COOLING_ENTITIES,
    CONF_DAILY_BUDGET,
    CONF_DAILY_RUN_ENTITIES,
    CONF_DETECTORS,
    CONF_DIGEST_TIME,
    CONF_IGNORED_ENTITIES,
    CONF_NOTIFY_SERVICE,
    CONF_OUTDOOR_ENTITY,
    CONF_PERSON,
    CONF_QUIET_END,
    CONF_QUIET_START,
    CONF_SHADOW_MODE,
    CONF_WEATHER_ENTITY,
    DEFAULT_SHADOW_MODE,
    DOMAIN,
    SECTION_DELIVERY,
    SECTION_DEVICES,
    SUBENTRY_RECIPIENT,
)
from .core.delivery import (
    DEFAULT_DAILY_BUDGET,
    DEFAULT_DIGEST_TIME,
    DEFAULT_QUIET_END,
    DEFAULT_QUIET_START,
)
from .core.detectors import DETECTOR_IDS
from .core.models import Category

CONF_NAME = "name"

WEATHER_SELECTOR = EntitySelector(EntitySelectorConfig(domain="weather"))

USER_SCHEMA = vol.Schema({vol.Optional(CONF_WEATHER_ENTITY): WEATHER_SELECTOR})

DELIVERY_KEYS = (CONF_DIGEST_TIME, CONF_QUIET_START, CONF_QUIET_END, CONF_DAILY_BUDGET)
DEVICE_KEYS = (
    CONF_OUTDOOR_ENTITY,
    CONF_DAILY_RUN_ENTITIES,
    CONF_APPLIANCE_ENTITIES,
    CONF_COOLING_ENTITIES,
    CONF_BASELINE_ENTITIES,
    CONF_IGNORED_ENTITIES,
)

FORM_KEYS = frozenset(
    {
        CONF_SHADOW_MODE,
        CONF_DETECTORS,
        CONF_WEATHER_ENTITY,
        *DELIVERY_KEYS,
        *DEVICE_KEYS,
    }
)


def _entities(**config: Any) -> EntitySelector:
    return EntitySelector(EntitySelectorConfig(multiple=True, **config))


OPTIONS_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_SHADOW_MODE): bool,
        vol.Required(CONF_DETECTORS): SelectSelector(
            SelectSelectorConfig(
                options=list(DETECTOR_IDS),
                multiple=True,
                mode=SelectSelectorMode.LIST,
                translation_key=CONF_DETECTORS,
            )
        ),
        vol.Optional(CONF_WEATHER_ENTITY): WEATHER_SELECTOR,
        vol.Required(SECTION_DELIVERY): section(
            vol.Schema(
                {
                    vol.Required(CONF_DIGEST_TIME): TimeSelector(),
                    vol.Required(CONF_QUIET_START): TimeSelector(),
                    vol.Required(CONF_QUIET_END): TimeSelector(),
                    vol.Required(CONF_DAILY_BUDGET): NumberSelector(
                        NumberSelectorConfig(
                            min=0, max=30, step=1, mode=NumberSelectorMode.BOX
                        )
                    ),
                }
            ),
            {"collapsed": True},
        ),
        vol.Required(SECTION_DEVICES): section(
            vol.Schema(
                {
                    vol.Optional(CONF_OUTDOOR_ENTITY): EntitySelector(
                        EntitySelectorConfig(
                            domain="sensor", device_class="temperature"
                        )
                    ),
                    vol.Optional(CONF_DAILY_RUN_ENTITIES): _entities(
                        domain=[
                            "switch",
                            "input_boolean",
                            "fan",
                            "sensor",
                            "binary_sensor",
                        ]
                    ),
                    vol.Optional(CONF_APPLIANCE_ENTITIES): _entities(
                        domain="sensor", device_class="power"
                    ),
                    vol.Optional(CONF_COOLING_ENTITIES): _entities(
                        domain="sensor", device_class="power"
                    ),
                    vol.Optional(CONF_BASELINE_ENTITIES): _entities(domain="sensor"),
                    vol.Optional(CONF_IGNORED_ENTITIES): _entities(),
                }
            ),
            {"collapsed": False},
        ),
    }
)

OPTION_DEFAULTS: dict[str, Any] = {
    CONF_SHADOW_MODE: DEFAULT_SHADOW_MODE,
    CONF_DETECTORS: list(DETECTOR_IDS),
    CONF_DIGEST_TIME: DEFAULT_DIGEST_TIME.isoformat(),
    CONF_QUIET_START: DEFAULT_QUIET_START.isoformat(),
    CONF_QUIET_END: DEFAULT_QUIET_END.isoformat(),
    CONF_DAILY_BUDGET: DEFAULT_DAILY_BUDGET,
}


class NudoroConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up Nudoro. Only one instance is allowed (see manifest)."""

    VERSION = 1
    # Each minor version switches on the detectors it added (see __init__).
    MINOR_VERSION = 5

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick the weather entity. Nudoro always starts in shadow mode."""
        if user_input is not None:
            options: dict[str, Any] = dict(OPTION_DEFAULTS)
            if weather := user_input.get(CONF_WEATHER_ENTITY):
                options[CONF_WEATHER_ENTITY] = weather
            return self.async_create_entry(title="Nudoro", data={}, options=options)

        suggested: dict[str, Any] = {}
        if weather_entities := sorted(self.hass.states.async_entity_ids("weather")):
            suggested[CONF_WEATHER_ENTITY] = weather_entities[0]
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(USER_SCHEMA, suggested),
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> NudoroOptionsFlow:
        """Return the options flow."""
        return NudoroOptionsFlow()

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        """Recipients are subentries: one per phone or notify service."""
        return {SUBENTRY_RECIPIENT: RecipientSubentryFlow}


class NudoroOptionsFlow(OptionsFlowWithReload):
    """Change Nudoro options. The entry reloads after saving."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show and save the options. Sections are stored flat."""
        if user_input is not None:
            # Keep what the panel set (groups, wait times); the form owns the rest.
            options = {
                key: value
                for key, value in self.config_entry.options.items()
                if key not in FORM_KEYS
            }
            options.update(
                {
                    key: value
                    for key, value in user_input.items()
                    if key not in (SECTION_DELIVERY, SECTION_DEVICES)
                }
            )
            options.update(user_input.get(SECTION_DELIVERY, {}))
            options.update(
                {
                    key: value
                    for key, value in user_input.get(SECTION_DEVICES, {}).items()
                    if value
                }
            )
            options[CONF_DAILY_BUDGET] = int(options[CONF_DAILY_BUDGET])
            return self.async_create_entry(data=options)
        current = {**OPTION_DEFAULTS, **self.config_entry.options}
        if not current.get(CONF_OUTDOOR_ENTITY) and (
            suggestion := suggested_outdoor_entity(self.hass)
        ):
            # Nudoro proposes the outdoor thermometer it found; saving confirms it.
            current[CONF_OUTDOOR_ENTITY] = suggestion
        suggested = {
            key: value
            for key, value in current.items()
            if key not in DELIVERY_KEYS and key not in DEVICE_KEYS
        }
        suggested[SECTION_DELIVERY] = {key: current[key] for key in DELIVERY_KEYS}
        suggested[SECTION_DEVICES] = {
            key: current[key] for key in DEVICE_KEYS if key in current
        }
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(OPTIONS_SCHEMA, suggested),
        )


def suggested_outdoor_entity(hass: HomeAssistant) -> str | None:
    """Return the outdoor thermometer Nudoro would pick, if any."""
    from .runtime import NudoroRuntime

    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        runtime: NudoroRuntime = entry.runtime_data
        if runtime.baseline.outdoor_entity:
            return runtime.baseline.outdoor_entity
        candidates = runtime.outdoor_candidates()
        if candidates and candidates[0]["suggested"]:
            return candidates[0]["entity_id"]
    return None


def notify_services(hass: HomeAssistant) -> list[SelectOptionDict]:
    """Return the notification targets a recipient can use, phones first."""
    return [
        SelectOptionDict(value=target["value"], label=target["name"])
        for target in notify_targets(hass)
    ]


def _recipient_schema(services: list[SelectOptionDict]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_NAME): TextSelector(),
            vol.Required(CONF_NOTIFY_SERVICE): SelectSelector(
                SelectSelectorConfig(
                    options=services,
                    mode=SelectSelectorMode.DROPDOWN,
                    custom_value=True,
                )
            ),
            vol.Optional(CONF_PERSON): EntitySelector(
                EntitySelectorConfig(domain="person")
            ),
            vol.Required(CONF_ADMIN): BooleanSelector(),
            vol.Required(CONF_CATEGORIES): SelectSelector(
                SelectSelectorConfig(
                    options=[category.value for category in Category],
                    multiple=True,
                    mode=SelectSelectorMode.LIST,
                    translation_key=CONF_CATEGORIES,
                )
            ),
        }
    )


class RecipientSubentryFlow(ConfigSubentryFlow):
    """Add or change a recipient: a phone and the categories it receives."""

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Add a recipient."""
        services = notify_services(self.hass)
        errors: dict[str, str] = {}
        if user_input is not None:
            data, errors = self._validate(user_input)
            if not errors:
                return self.async_create_entry(title=user_input[CONF_NAME], data=data)
        is_first = not any(
            sub.subentry_type == SUBENTRY_RECIPIENT
            for sub in self._get_entry().subentries.values()
        )
        service = services[0]["value"] if services else None
        suggested = user_input or {
            CONF_NAME: services[0]["label"] if services else "",
            CONF_NOTIFY_SERVICE: service,
            CONF_ADMIN: is_first,
            CONF_CATEGORIES: [],
        }
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                _recipient_schema(services), suggested
            ),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Change a recipient."""
        subentry = self._get_reconfigure_subentry()
        services = notify_services(self.hass)
        errors: dict[str, str] = {}
        if user_input is not None:
            data, errors = self._validate(user_input)
            if not errors:
                return self.async_update_and_abort(
                    self._get_entry(),
                    subentry,
                    title=user_input[CONF_NAME],
                    data=data,
                )
        suggested = user_input or {CONF_NAME: subentry.title, **subentry.data}
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                _recipient_schema(services), suggested
            ),
            errors=errors,
        )

    def _validate(
        self, user_input: dict[str, Any]
    ) -> tuple[dict[str, Any], dict[str, str]]:
        service = normalize_target(self.hass, user_input.get(CONF_NOTIFY_SERVICE))
        if service is None:
            return {}, {CONF_NOTIFY_SERVICE: "unknown_service"}
        data: dict[str, Any] = {
            CONF_NOTIFY_SERVICE: service,
            CONF_ADMIN: bool(user_input.get(CONF_ADMIN, False)),
            CONF_CATEGORIES: list(user_input.get(CONF_CATEGORIES, [])),
        }
        if person := user_input.get(CONF_PERSON):
            data[CONF_PERSON] = person
        return data, {}
