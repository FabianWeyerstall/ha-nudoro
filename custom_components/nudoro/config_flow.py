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
import voluptuous as vol

from .const import CONF_SHADOW_MODE, DEFAULT_SHADOW_MODE, DOMAIN

OPTIONS_SCHEMA = vol.Schema({vol.Required(CONF_SHADOW_MODE): bool})


class NudoroConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up Nudoro. Only one instance is allowed (see manifest)."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm the setup. Nudoro always starts in shadow mode."""
        if user_input is not None:
            return self.async_create_entry(
                title="Nudoro",
                data={},
                options={CONF_SHADOW_MODE: DEFAULT_SHADOW_MODE},
            )
        return self.async_show_form(step_id="user")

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
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                OPTIONS_SCHEMA, self.config_entry.options
            ),
        )
