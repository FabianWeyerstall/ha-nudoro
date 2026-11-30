"""Switch: shadow mode on or off."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CONF_SHADOW_MODE
from .entity import nudoro_device
from .runtime import NudoroConfigEntry, NudoroRuntime

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NudoroConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the shadow mode switch."""
    async_add_entities([ShadowModeSwitch(entry.runtime_data)])


class ShadowModeSwitch(SwitchEntity):
    """On: Nudoro only records what it would have said. Off: it delivers."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_translation_key = "shadow_mode"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, runtime: NudoroRuntime) -> None:
        """Create the switch."""
        self.runtime = runtime
        entry_id = runtime.entry.entry_id
        self._attr_unique_id = f"{entry_id}_shadow_mode"
        self._attr_device_info = nudoro_device(entry_id)

    @property
    def is_on(self) -> bool:
        """Return whether shadow mode is on."""
        return self.runtime.shadow_mode

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Switch shadow mode on. The entry reloads."""
        self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Switch shadow mode off. The entry reloads."""
        self._set(False)

    def _set(self, value: bool) -> None:
        entry = self.runtime.entry
        if entry.options.get(CONF_SHADOW_MODE) == value:
            return
        self.hass.config_entries.async_update_entry(
            entry, options={**entry.options, CONF_SHADOW_MODE: value}
        )
        self.hass.config_entries.async_schedule_reload(entry.entry_id)
