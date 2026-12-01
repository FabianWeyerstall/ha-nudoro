"""What all Nudoro entities share: one service device."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo

from .const import DOMAIN


def nudoro_device(entry_id: str) -> DeviceInfo:
    """Return the device all Nudoro entities belong to."""
    return DeviceInfo(
        identifiers={(DOMAIN, entry_id)},
        name="Nudoro",
        entry_type=DeviceEntryType.SERVICE,
    )
