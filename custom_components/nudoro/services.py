"""Actions: answer findings and read them from scripts and automations."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.util import dt as dt_util
import voluptuous as vol

from .const import DOMAIN
from .core.models import FeedbackKind
from .core.report import finding_details, visible_open_findings
from .runtime import NudoroRuntime

ATTR_FINDING_ID: Final = "finding_id"
ATTR_FEEDBACK: Final = "feedback"
ATTR_MINUTES: Final = "minutes"
ATTR_INCLUDE_HIDDEN: Final = "include_hidden"

_FINDING_SCHEMA: Final = vol.Schema({vol.Required(ATTR_FINDING_ID): cv.string})


def _runtime(hass: HomeAssistant) -> NudoroRuntime:
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    if not entries:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="not_loaded"
        )
    return entries[0].runtime_data


def _finding(runtime: NudoroRuntime, finding_id: str):
    if (finding := runtime.store.find(finding_id)) is None:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="finding_not_found",
            translation_placeholders={"finding_id": finding_id},
        )
    return finding


@callback
def async_register_services(hass: HomeAssistant) -> None:
    """Register Nudoro's actions."""

    async def feedback(call: ServiceCall) -> None:
        runtime = _runtime(hass)
        finding = _finding(runtime, call.data[ATTR_FINDING_ID])
        value = call.data[ATTR_FEEDBACK]
        if value == "none":
            runtime.store.set_feedback(finding.uid, None, dt_util.utcnow())
            runtime.async_store_changed()
            return
        await runtime.async_answer(
            finding, "HELPFUL" if value == FeedbackKind.HELPFUL else "ANNOYING"
        )

    async def acknowledge(call: ServiceCall) -> None:
        runtime = _runtime(hass)
        await runtime.async_answer(_finding(runtime, call.data[ATTR_FINDING_ID]), "ACK")

    async def snooze(call: ServiceCall) -> None:
        runtime = _runtime(hass)
        finding = _finding(runtime, call.data[ATTR_FINDING_ID])
        runtime.store.snooze(
            finding.uid, dt_util.utcnow() + timedelta(minutes=call.data[ATTR_MINUTES])
        )
        await runtime.async_clear_notifications(finding)
        runtime.async_store_changed()

    async def get_findings(call: ServiceCall) -> ServiceResponse:
        runtime = _runtime(hass)
        now = dt_util.utcnow()
        if call.data[ATTR_INCLUDE_HIDDEN]:
            findings = runtime.store.open_findings()
        else:
            findings = visible_open_findings(runtime.store, now)
        return {"findings": [finding_details(finding) for finding in findings]}

    async def send_digest(call: ServiceCall) -> ServiceResponse:
        return {"sent": await _runtime(hass).async_send_digest()}

    hass.services.async_register(
        DOMAIN,
        "feedback",
        feedback,
        schema=_FINDING_SCHEMA.extend(
            {vol.Required(ATTR_FEEDBACK): vol.In(["helpful", "annoying", "none"])}
        ),
    )
    hass.services.async_register(
        DOMAIN, "acknowledge", acknowledge, schema=_FINDING_SCHEMA
    )
    hass.services.async_register(
        DOMAIN,
        "snooze",
        snooze,
        schema=_FINDING_SCHEMA.extend(
            {
                vol.Optional(ATTR_MINUTES, default=60): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=7 * 24 * 60)
                )
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        "get_findings",
        get_findings,
        schema=vol.Schema(
            {vol.Optional(ATTR_INCLUDE_HIDDEN, default=False): cv.boolean}
        ),
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        "send_digest",
        send_digest,
        supports_response=SupportsResponse.OPTIONAL,
    )
