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
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TimeSelector,
)
import voluptuous as vol

from .const import (
    CONF_ADMIN,
    CONF_CATEGORIES,
    CONF_DAILY_BUDGET,
    CONF_DETECTORS,
    CONF_DIGEST_TIME,
    CONF_NOTIFY_SERVICE,
    CONF_PERSON,
    CONF_QUIET_END,
    CONF_QUIET_START,
    CONF_SHADOW_MODE,
    CONF_WEATHER_ENTITY,
    DEFAULT_SHADOW_MODE,
    DOMAIN,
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
        vol.Required(CONF_DIGEST_TIME): TimeSelector(),
        vol.Required(CONF_QUIET_START): TimeSelector(),
        vol.Required(CONF_QUIET_END): TimeSelector(),
        vol.Required(CONF_DAILY_BUDGET): NumberSelector(
            NumberSelectorConfig(min=0, max=30, step=1, mode=NumberSelectorMode.BOX)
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
    # 2: the baseline detector exists and is switched on for existing setups.
    MINOR_VERSION = 2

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
        """Show and save the options."""
        if user_input is not None:
            user_input[CONF_DAILY_BUDGET] = int(user_input[CONF_DAILY_BUDGET])
            return self.async_create_entry(data=user_input)
        current = {**OPTION_DEFAULTS, **self.config_entry.options}
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(OPTIONS_SCHEMA, current),
        )


def notify_services(hass: HomeAssistant) -> list[str]:
    """Return the notify services a recipient can use, phones first."""
    services = [
        name
        for name in hass.services.async_services_for_domain("notify")
        if name not in ("send_message", "persistent_notification")
    ]
    return sorted(services, key=lambda name: (not name.startswith("mobile_app_"), name))


def _recipient_schema(services: list[str]) -> vol.Schema:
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


def _suggested_name(
    hass: HomeAssistant, service: str | None, person: str | None
) -> str:
    if person and (state := hass.states.get(person)) is not None:
        return state.name
    if service:
        return service.removeprefix("mobile_app_").replace("_", " ").title()
    return ""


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
        service = services[0] if services else None
        suggested = user_input or {
            CONF_NAME: _suggested_name(self.hass, service, None),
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
        service = str(user_input.get(CONF_NOTIFY_SERVICE, "")).removeprefix("notify.")
        if not self.hass.services.has_service("notify", service):
            return {}, {CONF_NOTIFY_SERVICE: "unknown_service"}
        data: dict[str, Any] = {
            CONF_NOTIFY_SERVICE: service,
            CONF_ADMIN: bool(user_input.get(CONF_ADMIN, False)),
            CONF_CATEGORIES: list(user_input.get(CONF_CATEGORIES, [])),
        }
        if person := user_input.get(CONF_PERSON):
            data[CONF_PERSON] = person
        return data, {}
