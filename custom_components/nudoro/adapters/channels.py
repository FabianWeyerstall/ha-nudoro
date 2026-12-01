"""Push channel: Companion App notifications with buttons.

Buttons answer through the ``mobile_app_notification_action`` event. Each
notification carries a tag, so Nudoro can remove it when the situation is over
or someone answered on another phone. Android shows the first three buttons,
iOS shows all of them on a long press.
"""

from __future__ import annotations

from collections.abc import Sequence
import logging
from typing import Any, Final

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
import voluptuous as vol

from ..core.delivery import Recipient
from ..core.models import Finding, Severity
from ..core.texts import finding_text, ui_text
from .targets import is_entity_target

_LOGGER = logging.getLogger(__name__)

ACTION_PREFIX: Final = "NUDORO_"
# Button kinds in the order the phone shows them.
ACTION_KINDS: Final = ("ACK", "LATER", "ANNOYING", "HELPFUL")
_ACTION_LABELS: Final = {
    "ACK": "acknowledge",
    "LATER": "later",
    "ANNOYING": "annoying",
    "HELPFUL": "helpful",
}
DIGEST_TAG: Final = "nudoro-digest"
PANEL_PATH: Final = "/nudoro"
# A brief lists at most this many findings; the rest are in the panel.
DIGEST_LIMIT: Final = 8


def action_id(kind: str, token: str) -> str:
    """Return the button ID for a finding."""
    return f"{ACTION_PREFIX}{kind}_{token}"


def parse_action(action: Any) -> tuple[str, str] | None:
    """Return (kind, token) for one of Nudoro's buttons, else None."""
    if not isinstance(action, str) or not action.startswith(ACTION_PREFIX):
        return None
    kind, _, token = action.removeprefix(ACTION_PREFIX).partition("_")
    if kind not in ACTION_KINDS or not token:
        return None
    return kind, token


def tag_for(finding: Finding) -> str:
    """Return the notification tag of a finding."""
    return f"nudoro-{finding.token}"


class PushChannel:
    """Sends findings to notify services, usually ``notify.mobile_app_*``."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Remember Home Assistant; the language is read on every send."""
        self.hass = hass

    @property
    def language(self) -> str:
        """Return the home's language."""
        return self.hass.config.language

    async def async_push(self, recipient: Recipient, finding: Finding) -> bool:
        """Send one finding with buttons. Return whether it went out."""
        language = self.language
        critical = finding.severity is Severity.CRITICAL
        data: dict[str, Any] = {
            "tag": tag_for(finding),
            "group": "nudoro",
            "url": PANEL_PATH,
            "clickAction": PANEL_PATH,
            "actions": [
                {
                    "action": action_id(kind, finding.token),
                    "title": ui_text(_ACTION_LABELS[kind], language),
                }
                for kind in ACTION_KINDS
            ],
        }
        if critical:
            data["push"] = {"interruption-level": "time-sensitive"}
            data["priority"] = "high"
            data["ttl"] = 0
        return await self._async_send(
            recipient,
            {
                "title": ui_text("title", language),
                "message": finding_text(finding, language),
                "data": data,
            },
        )

    async def async_resolved(self, recipient: Recipient, finding: Finding) -> bool:
        """Replace a finding's push with a quiet "all clear".

        Same tag, so the phone swaps the warning for the all-clear instead of
        adding a notification; no sound, no buttons.
        """
        language = self.language
        data = finding.reason_data
        subject = data.get("entity") or data.get("source")
        message = (
            ui_text("resolved", language).format(subject=subject)
            if subject
            else f"✓ {finding_text(finding, language)}"
        )
        return await self._async_send(
            recipient,
            {
                "title": ui_text("resolved_title", language),
                "message": message,
                "data": {
                    "tag": tag_for(finding),
                    "group": "nudoro",
                    "url": PANEL_PATH,
                    "clickAction": PANEL_PATH,
                    "push": {"interruption-level": "passive"},
                    "channel": "Nudoro",
                    "importance": "low",
                },
            },
        )

    async def async_clear(self, recipient: Recipient, finding: Finding) -> None:
        """Remove a finding's notification from the recipient's phone."""
        if is_entity_target(recipient.notify_service):
            # Notify entities cannot take a notification back.
            return
        await self._async_send(
            recipient,
            {"message": "clear_notification", "data": {"tag": tag_for(finding)}},
        )

    async def async_digest(
        self, recipient: Recipient, findings: Sequence[Finding], *, shadow: bool = False
    ) -> bool:
        """Send the daily brief: one line per finding, or that all is well."""
        language = self.language
        lines = [
            f"• {finding_text(finding, language)}"
            for finding in findings[:DIGEST_LIMIT]
        ]
        if (more := len(findings) - DIGEST_LIMIT) > 0:
            lines.append(ui_text("digest_more", language).format(count=more))
        if not lines:
            lines.append(ui_text("digest_nothing", language))
        if shadow:
            lines.append(ui_text("digest_shadow", language))
        return await self._async_send(
            recipient,
            {
                "title": ui_text("digest_title", language),
                "message": "\n".join(lines),
                "data": {
                    "tag": DIGEST_TAG,
                    "group": "nudoro",
                    "url": PANEL_PATH,
                    "clickAction": PANEL_PATH,
                },
            },
        )

    async def _async_send(self, recipient: Recipient, payload: dict[str, Any]) -> bool:
        if is_entity_target(recipient.notify_service):
            return await self._async_send_entity(recipient, payload)
        service = recipient.notify_service.removeprefix("notify.")
        if not self.hass.services.has_service("notify", service):
            _LOGGER.warning(
                "Notify service notify.%s for %s does not exist",
                service,
                recipient.name,
            )
            return False
        try:
            await self.hass.services.async_call(
                "notify", service, payload, blocking=True
            )
        except (HomeAssistantError, vol.Invalid) as err:
            _LOGGER.warning(
                "Could not notify %s via notify.%s: %s", recipient.name, service, err
            )
            return False
        return True

    async def _async_send_entity(
        self, recipient: Recipient, payload: dict[str, Any]
    ) -> bool:
        """Send title and message to a notify entity (no buttons there)."""
        entity_id = recipient.notify_service
        if self.hass.states.get(entity_id) is None:
            _LOGGER.warning(
                "Notify entity %s for %s does not exist", entity_id, recipient.name
            )
            return False
        data: dict[str, Any] = {"entity_id": entity_id, "message": payload["message"]}
        if title := payload.get("title"):
            data["title"] = title
        try:
            await self.hass.services.async_call(
                "notify", "send_message", data, blocking=True
            )
        except (HomeAssistantError, vol.Invalid) as err:
            _LOGGER.warning(
                "Could not notify %s via %s: %s", recipient.name, entity_id, err
            )
            return False
        return True
