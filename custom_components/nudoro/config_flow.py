"""Config flow for Nudoro."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)
import voluptuous as vol

from .const import (
    CONF_DETECTORS,
    CONF_SHADOW_MODE,
    CONF_WEATHER_ENTITY,
    DEFAULT_SHADOW_MODE,
    DOMAIN,
)
from .core.detectors import DETECTOR_IDS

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
    }
)


class NudoroConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up Nudoro. Only one instance is allowed (see manifest)."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick the weather entity. Nudoro always starts in shadow mode."""
        if user_input is not None:
            options: dict[str, Any] = {
                CONF_SHADOW_MODE: DEFAULT_SHADOW_MODE,
                CONF_DETECTORS: list(DETECTOR_IDS),
            }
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


class NudoroOptionsFlow(OptionsFlowWithReload):
    """Change Nudoro options. The entry reloads after saving."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show and save the options."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        current = {
            CONF_SHADOW_MODE: DEFAULT_SHADOW_MODE,
            CONF_DETECTORS: list(DETECTOR_IDS),
            **self.config_entry.options,
        }
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(OPTIONS_SCHEMA, current),
        )
