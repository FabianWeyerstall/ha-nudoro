"""Where notifications can go: phones (Companion App), other notify services
and notify entities.

Legacy notify services (``notify.mobile_app_pixel``) are stored without the
``notify.`` prefix; notify entities are stored with their entity ID
(``notify.kitchen_display``). Only the Companion App supports buttons.
"""

from __future__ import annotations

from typing import Any, Final

from homeassistant.core import HomeAssistant

_NOT_A_TARGET: Final = frozenset({"send_message", "persistent_notification"})


def is_entity_target(target: str) -> bool:
    """Return whether a stored target is a notify entity."""
    return "." in target


def notify_targets(hass: HomeAssistant) -> list[dict[str, Any]]:
    """Return every place a recipient can be notified, phones first."""
    targets: list[dict[str, Any]] = []
    for service in hass.services.async_services_for_domain("notify"):
        if service in _NOT_A_TARGET:
            continue
        app = service.startswith("mobile_app_")
        targets.append(
            {
                "value": service,
                "name": service.removeprefix("mobile_app_").replace("_", " ").title()
                if app
                else service,
                "kind": "app" if app else "service",
            }
        )
    targets += [
        {"value": state.entity_id, "name": state.name, "kind": "entity"}
        for state in hass.states.async_all("notify")
    ]
    order = {"app": 0, "entity": 1, "service": 2}
    targets.sort(key=lambda t: (order[t["kind"]], t["name"].lower()))
    return targets


def normalize_target(hass: HomeAssistant, raw: Any) -> str | None:
    """Return the target to store, or None if it does not exist."""
    value = str(raw or "").strip()
    if not value:
        return None
    if value.startswith("notify.") and hass.states.get(value) is not None:
        return value
    service = value.removeprefix("notify.")
    if hass.services.has_service("notify", service):
        return service
    return None
