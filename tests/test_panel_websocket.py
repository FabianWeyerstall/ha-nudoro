"""Tests for the panel registration and its WebSocket commands."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, Mock, patch

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from custom_components.nudoro.const import CONF_DETECTORS, CONF_SHADOW_MODE, DOMAIN
from custom_components.nudoro.core.detectors import DETECTOR_IDS
from custom_components.nudoro.panel import PANEL_URL_PATH

DOOR = "binary_sensor.front_door"


async def setup_with_open_door(hass: HomeAssistant) -> MockConfigEntry:
    """Set up Nudoro with one finding: everybody away, front door open."""
    hass.states.async_set("person.fabian", "not_home")
    hass.states.async_set(
        DOOR, "on", {"device_class": "door", "friendly_name": "Front door"}
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        options={CONF_SHADOW_MODE: True, CONF_DETECTORS: list(DETECTOR_IDS)},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def ws_call(client: Any, **message: Any) -> dict[str, Any]:
    """Send one command and return the response."""
    await client.send_json_auto_id(message)
    return await client.receive_json()


async def test_overview(
    hass: HomeAssistant, hass_ws_client: WebSocketGenerator
) -> None:
    """The overview lists open findings, the log and all detectors."""
    await setup_with_open_door(hass)
    client = await hass_ws_client(hass)
    response = await ws_call(client, type="nudoro/overview")
    assert response["success"]
    result = response["result"]
    assert result["shadow_mode"] is True
    assert result["coverage"]["openings"] >= 1
    assert result["delivery"]["recipients"] == []
    assert [d["id"] for d in result["detectors"]] == list(DETECTOR_IDS)
    [finding] = result["open"]
    assert finding["key"] == f"nobody_home_open:{DOOR}"
    assert finding["reason_key"] == "nobody_home_open"
    assert finding["reason_data"] == {"entity": "Front door"}
    assert [f["uid"] for f in result["log"]] == [finding["uid"]]
    nobody_home = next(d for d in result["detectors"] if d["id"] == "nobody_home_open")
    assert nobody_home["total"] == 1
    assert nobody_home["unrated"] == 1


async def test_rate_acknowledge_restore(
    hass: HomeAssistant, hass_ws_client: WebSocketGenerator
) -> None:
    """Rating, acknowledging and restoring change the finding and the sensor."""
    entry = await setup_with_open_door(hass)
    client = await hass_ws_client(hass)
    uid = (await ws_call(client, type="nudoro/overview"))["result"]["open"][0]["uid"]

    rated = await ws_call(
        client, type="nudoro/feedback", finding_id=uid, feedback="helpful"
    )
    assert rated["success"]
    assert rated["result"]["feedback"] == "helpful"

    acknowledged = await ws_call(client, type="nudoro/acknowledge", finding_id=uid)
    assert acknowledged["result"]["acknowledged_at"] is not None
    await hass.async_block_till_done()
    overview = (await ws_call(client, type="nudoro/overview"))["result"]
    assert overview["open"] == []
    assert [f["uid"] for f in overview["hidden"]] == [uid]
    sensor = hass.states.get("sensor.nudoro_open_findings")
    assert sensor is not None and sensor.state == "0"

    await ws_call(client, type="nudoro/restore", finding_id=uid)
    overview = (await ws_call(client, type="nudoro/overview"))["result"]
    assert [f["uid"] for f in overview["open"]] == [uid]
    assert entry.runtime_data.store.find(uid).feedback.value == "helpful"


async def test_snooze_and_clear_rating(
    hass: HomeAssistant, hass_ws_client: WebSocketGenerator
) -> None:
    """Snoozing hides the finding; a rating of None clears the verdict."""
    await setup_with_open_door(hass)
    client = await hass_ws_client(hass)
    uid = (await ws_call(client, type="nudoro/overview"))["result"]["open"][0]["uid"]

    snoozed = await ws_call(client, type="nudoro/snooze", finding_id=uid, minutes=30)
    assert snoozed["result"]["snoozed_until"] is not None
    cleared = await ws_call(
        client, type="nudoro/feedback", finding_id=uid, feedback=None
    )
    assert cleared["result"]["feedback"] is None
    overview = (await ws_call(client, type="nudoro/overview"))["result"]
    assert overview["open"] == []


async def test_errors(hass: HomeAssistant, hass_ws_client: WebSocketGenerator) -> None:
    """Unknown findings and invalid ratings are refused."""
    await setup_with_open_door(hass)
    client = await hass_ws_client(hass)
    missing = await ws_call(client, type="nudoro/acknowledge", finding_id="nope")
    assert missing["error"]["code"] == "not_found"
    invalid = await ws_call(
        client, type="nudoro/feedback", finding_id="nope", feedback="great"
    )
    assert invalid["error"]["code"] == "invalid_format"


async def test_not_loaded(
    hass: HomeAssistant, hass_ws_client: WebSocketGenerator
) -> None:
    """Without a loaded entry the panel gets a clear error."""
    entry = await setup_with_open_door(hass)
    client = await hass_ws_client(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)
    response = await ws_call(client, type="nudoro/overview")
    assert response["error"]["code"] == "not_loaded"


async def test_admin_only(
    hass: HomeAssistant,
    hass_ws_client: WebSocketGenerator,
    hass_read_only_access_token: str,
) -> None:
    """Non-admin users cannot read or change findings."""
    await setup_with_open_door(hass)
    client = await hass_ws_client(hass, hass_read_only_access_token)
    response = await ws_call(client, type="nudoro/overview")
    assert response["error"]["code"] == "unauthorized"


async def test_panel_registered_for_admins(hass: HomeAssistant) -> None:
    """With a frontend, the panel is added (admins only) and removed on unload."""
    hass.config.components.add("frontend")
    hass.http = Mock(async_register_static_paths=AsyncMock(), register_view=Mock())
    with (
        patch(
            "custom_components.nudoro.panel.panel_custom.async_register_panel",
            AsyncMock(),
        ) as register,
        patch("custom_components.nudoro.panel.frontend.async_remove_panel") as remove,
    ):
        entry = await setup_with_open_door(hass)
        register.assert_awaited_once()
        kwargs = register.await_args.kwargs
        assert kwargs["frontend_url_path"] == PANEL_URL_PATH
        assert kwargs["webcomponent_name"] == "nudoro-panel"
        assert kwargs["require_admin"] is True
        assert kwargs["module_url"].startswith("/nudoro_panel/nudoro-panel.js?v=")
        hass.http.async_register_static_paths.assert_awaited_once()
        [view] = hass.http.register_view.call_args.args
        assert view.url == "/nudoro_panel/nudoro-panel.js"
        assert view.requires_auth is False

        assert await hass.config_entries.async_unload(entry.entry_id)
        remove.assert_called_once_with(hass, PANEL_URL_PATH, warn_if_unknown=False)


async def test_ignore_from_the_panel(
    hass: HomeAssistant, hass_ws_client: WebSocketGenerator
) -> None:
    """Ignoring a device in the panel closes its finding after the reload."""
    entry = await setup_with_open_door(hass)
    client = await hass_ws_client(hass)
    response = await ws_call(client, type="nudoro/ignore", entity_id=DOOR)
    assert response["result"] == {"ignored": [DOOR]}
    await hass.async_block_till_done()
    assert entry.options["ignored_entities"] == [DOOR]
    assert entry.runtime_data.store.open_findings() == []
    overview = (await ws_call(client, type="nudoro/overview"))["result"]
    assert overview["coverage"]["ignored"] == [DOOR]

    response = await ws_call(client, type="nudoro/ignore", entity_id=DOOR, ignore=False)
    assert response["result"] == {"ignored": []}
    await hass.async_block_till_done()
    assert "ignored_entities" not in entry.options


async def test_confirm_and_change_the_outdoor_thermometer(
    hass: HomeAssistant, hass_ws_client: WebSocketGenerator
) -> None:
    """The suggestion is shown, can be confirmed, swapped and reset."""
    for entity_id, name in (
        ("sensor.aussentemperatur", "Außentemperatur"),
        ("sensor.garten_thermometer", "Garten"),
    ):
        hass.states.async_set(
            entity_id,
            "4",
            {
                "device_class": "temperature",
                "state_class": "measurement",
                "friendly_name": name,
            },
        )
    entry = await setup_with_open_door(hass)
    client = await hass_ws_client(hass)
    coverage = (await ws_call(client, type="nudoro/overview"))["result"]["coverage"]
    assert coverage["outdoor_entity"] == "sensor.aussentemperatur"
    assert coverage["outdoor_confirmed"] is False
    assert coverage["outdoor_candidates"][0]["entity_id"] == ("sensor.aussentemperatur")

    await ws_call(
        client, type="nudoro/set_outdoor", entity_id="sensor.garten_thermometer"
    )
    await hass.async_block_till_done()
    coverage = (await ws_call(client, type="nudoro/overview"))["result"]["coverage"]
    assert coverage["outdoor_entity"] == "sensor.garten_thermometer"
    assert coverage["outdoor_confirmed"] is True
    assert entry.options["outdoor_entity"] == "sensor.garten_thermometer"

    response = await ws_call(client, type="nudoro/set_outdoor", entity_id="sensor.nope")
    assert response["error"]["code"] == "not_found"

    await ws_call(client, type="nudoro/set_outdoor", entity_id=None)
    await hass.async_block_till_done()
    assert "outdoor_entity" not in entry.options


async def test_panel_script_is_never_stale(
    hass: HomeAssistant, hass_client_no_auth: Any
) -> None:
    """The script is served with no-cache, so a browser reload gets updates."""
    from homeassistant.setup import async_setup_component

    from custom_components.nudoro.panel import PanelScriptView

    assert await async_setup_component(hass, "http", {})
    hass.http.register_view(PanelScriptView())
    client = await hass_client_no_auth()
    response = await client.get("/nudoro_panel/nudoro-panel.js?v=1")
    assert response.status == 200
    assert response.headers["Cache-Control"] == "no-cache"
    assert "customElements.define" in await response.text()
