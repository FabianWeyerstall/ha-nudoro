"""Nudoro as an LLM API: lets Assist and MCP agents ask "Anything notable?".

The tools only read findings and record answers. Nothing here can switch a
device, so an AI cannot get around the safety policy through Nudoro.
"""

from __future__ import annotations

from typing import Any, Final, override

from homeassistant.core import HomeAssistant
from homeassistant.helpers import llm
from homeassistant.util import dt as dt_util
import probatio

from .const import DOMAIN
from .core.report import visible_open_findings
from .core.texts import finding_text
from .runtime import NudoroRuntime

API_ID: Final = DOMAIN
API_NAME: Final = "Nudoro"
API_PROMPT: Final = (
    "Nudoro watches this home and keeps a short list of what is notable right "
    "now, each with a reason. When the user asks whether anything needs "
    "attention, what is going on at home, or 'Gibt es was?', call "
    "GetNotableFindings and summarise the result briefly, most important first. "
    "If there is nothing, say so. When the user says a hint was helpful or "
    "annoying, or that they have seen it, call AnswerFinding. These tools never "
    "switch devices."
)

_READ_ONLY: Final = llm.ToolAnnotations(
    read_only=True, destructive=False, idempotent=True, open_world=False
)
_ANSWER: Final = llm.ToolAnnotations(
    read_only=False, destructive=False, idempotent=True, open_world=False
)
_ANSWERS: Final = {
    "helpful": "HELPFUL",
    "annoying": "ANNOYING",
    "seen": "ACK",
    "later": "LATER",
}


def _runtime(hass: HomeAssistant) -> NudoroRuntime | None:
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    return entries[0].runtime_data if entries else None


class GetNotableFindingsTool(llm.Tool):
    """Return what is notable in the home right now."""

    name = "GetNotableFindings"
    title = "Get notable findings"
    description = (
        "Returns the open findings: what in the home needs attention right now, "
        "with a sentence, category, how long it has been going on and an ID."
    )
    parameters = probatio.Schema({})
    annotations = _READ_ONLY
    integration = DOMAIN

    @override
    async def async_call(
        self,
        hass: HomeAssistant,
        tool_input: llm.ToolInput,
        llm_context: llm.LLMContext,
    ) -> llm.ToolResult:
        """Read the visible open findings."""
        if (runtime := _runtime(hass)) is None:
            return llm.ToolResult(data={"error": "Nudoro is not set up"}, error=True)
        now = dt_util.utcnow()
        language = llm_context.language or hass.config.language
        findings: list[dict[str, Any]] = [
            {
                "finding_id": finding.uid,
                "text": finding_text(finding, language),
                "category": finding.category.value,
                "critical": finding.severity.value == "critical",
                "areas": list(finding.areas),
                "minutes_open": int((now - finding.detected_at).total_seconds() // 60),
            }
            for finding in visible_open_findings(runtime.store, now)
        ]
        return llm.ToolResult(data={"findings": findings, "count": len(findings)})


class AnswerFindingTool(llm.Tool):
    """Record what the user said about a finding."""

    name = "AnswerFinding"
    title = "Answer a finding"
    description = (
        "Records the user's answer to a finding: helpful, annoying, seen (hide it "
        "until the situation is over) or later (hide it for an hour)."
    )
    parameters = probatio.Schema(
        {
            probatio.Required(
                "finding_id", description="The finding_id from GetNotableFindings."
            ): str,
            probatio.Required(
                "answer", description="helpful, annoying, seen or later."
            ): probatio.In(list(_ANSWERS)),
        }
    )
    annotations = _ANSWER
    integration = DOMAIN

    @override
    async def async_call(
        self,
        hass: HomeAssistant,
        tool_input: llm.ToolInput,
        llm_context: llm.LLMContext,
    ) -> llm.ToolResult:
        """Apply the answer."""
        if (runtime := _runtime(hass)) is None:
            return llm.ToolResult(data={"error": "Nudoro is not set up"}, error=True)
        args = tool_input.tool_args
        answer = _ANSWERS.get(str(args.get("answer")))
        finding = runtime.store.find(str(args.get("finding_id", "")))
        if answer is None or finding is None:
            return llm.ToolResult(
                data={"error": "Unknown finding or answer"}, error=True
            )
        await runtime.async_answer(finding, answer)
        return llm.ToolResult(data={"success": True})


class NudoroAPI(llm.API):
    """The Nudoro tools for conversation agents and MCP clients."""

    @override
    async def async_get_api_instance(
        self, llm_context: llm.LLMContext
    ) -> llm.APIInstance:
        """Return the tools."""
        return llm.APIInstance(
            api=self,
            api_prompt=API_PROMPT,
            llm_context=llm_context,
            tools=[GetNotableFindingsTool(), AnswerFindingTool()],
        )


def async_register_llm_api(hass: HomeAssistant) -> Any:
    """Register the API and return the function that removes it again."""
    return llm.async_register_api(hass, NudoroAPI(hass=hass, id=API_ID, name=API_NAME))
