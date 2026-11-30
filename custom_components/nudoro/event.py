"""Event entity: fires for every new finding, for automations and dashboards."""

from __future__ import annotations

from typing import Final

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .core.models import Category, Finding
from .entity import nudoro_device
from .runtime import NudoroConfigEntry, NudoroRuntime

PARALLEL_UPDATES = 0

# The event type is the finding's category, so automations can filter on it.
EVENT_TYPES: Final = [category.value for category in Category]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NudoroConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the new finding event entity."""
    async_add_entities([NewFindingEvent(entry.runtime_data)])


class NewFindingEvent(EventEntity):
    """A new finding, with its reason and score as event attributes."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_translation_key = "new_finding"
    _attr_event_types = EVENT_TYPES

    def __init__(self, runtime: NudoroRuntime) -> None:
        """Create the event entity."""
        self.runtime = runtime
        entry_id = runtime.entry.entry_id
        self._attr_unique_id = f"{entry_id}_new_finding"
        self._attr_device_info = nudoro_device(entry_id)

    async def async_added_to_hass(self) -> None:
        """Listen for new findings."""
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, f"{self.runtime.signal}_new", self._handle_finding
            )
        )

    @callback
    def _handle_finding(self, finding: Finding) -> None:
        self._trigger_event(
            finding.category.value,
            {
                "finding_id": finding.uid,
                "detector": finding.detector,
                "reason": finding.reason,
                "severity": finding.severity.value,
                "score": finding.score,
                "tier": None if finding.tier is None else finding.tier.value,
                "shadow": finding.shadow,
                "entity_ids": list(finding.entity_ids),
            },
        )
        self.async_write_ha_state()
