"""Assist and MCP agents can ask Nudoro what is notable."""

from __future__ import annotations

from homeassistant.core import Context, HomeAssistant
from homeassistant.helpers import llm
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.nudoro.const import CONF_SHADOW_MODE, DOMAIN


async def call(api: llm.APIInstance, name: str, **args: str) -> llm.ToolResult:
    """Call a tool directly (the conversation trace needs extra packages)."""
    tool = next(tool for tool in api.tools if tool.name == name)
    return await tool.async_call(
        api.api.hass, llm.ToolInput(tool_name=name, tool_args=args), CONTEXT
    )


CONTEXT = llm.LLMContext(
    platform="test",
    context=Context(),
    language="de",
    assistant="conversation",
    device_id=None,
)


async def test_get_and_answer_findings(hass: HomeAssistant) -> None:
    """The API lists open findings in the user's language and takes answers."""
    hass.states.async_set("person.fabian", "not_home")
    hass.states.async_set(
        "binary_sensor.door", "on", {"device_class": "door", "friendly_name": "Haustür"}
    )
    entry = MockConfigEntry(
        domain=DOMAIN, minor_version=2, options={CONF_SHADOW_MODE: True}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert "nudoro" in [api.id for api in llm.async_get_apis(hass)]
    api = await llm.async_get_api(hass, "nudoro", CONTEXT)
    assert [tool.name for tool in api.tools] == ["GetNotableFindings", "AnswerFinding"]
    assert api.tools[0].annotations.read_only

    result = await call(api, "GetNotableFindings")
    assert result.data["count"] == 1
    finding = result.data["findings"][0]
    assert finding["text"] == "Niemand ist zu Hause und Haustür ist offen"
    assert finding["category"] == "security"

    result = await call(
        api, "AnswerFinding", finding_id=finding["finding_id"], answer="seen"
    )
    assert result.data == {"success": True}
    result = await call(api, "GetNotableFindings")
    assert result.data["count"] == 0

    result = await call(api, "AnswerFinding", finding_id="nope", answer="helpful")
    assert result.error

    # Unloading removes the API again.
    await hass.config_entries.async_unload(entry.entry_id)
    assert "nudoro" not in [api.id for api in llm.async_get_apis(hass)]
