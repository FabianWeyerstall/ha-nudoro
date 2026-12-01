"""Button: send the daily brief now."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import nudoro_device
from .runtime import NudoroConfigEntry, NudoroRuntime

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NudoroConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the daily brief button."""
    async_add_entities([SendDigestButton(entry.runtime_data)])


class SendDigestButton(ButtonEntity):
    """Send every recipient their daily brief right away."""

    _attr_has_entity_name = True
    _attr_translation_key = "send_digest"

    def __init__(self, runtime: NudoroRuntime) -> None:
        """Create the button."""
        self.runtime = runtime
        entry_id = runtime.entry.entry_id
        self._attr_unique_id = f"{entry_id}_send_digest"
        self._attr_device_info = nudoro_device(entry_id)

    async def async_press(self) -> None:
        """Send the brief now, to everyone, even with nothing new."""
        await self.runtime.async_send_test_digest()
