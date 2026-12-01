"""Usual open times come from the recorder's state history."""

from __future__ import annotations

from datetime import timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.recorder import Recorder
from homeassistant.core import Context, HomeAssistant
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)

from custom_components.nudoro.adapters.history import OpeningHistory
from custom_components.nudoro.adapters.signals import OriginLookup
from custom_components.nudoro.const import CONF_DETECTORS, CONF_SHADOW_MODE, DOMAIN

WINDOW = "binary_sensor.fenster_bad"
START = "2026-11-10 06:00:00+00:00"


@pytest.fixture(autouse=True)
def mock_recorder_before_hass(async_test_recorder: object) -> None:
    """Prepare the recorder before Home Assistant starts."""


async def test_usual_open_time_from_history(
    recorder_mock: Recorder, hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """Twelve short airings teach Nudoro what is usual for this window."""
    freezer.move_to(START)
    attrs = {"device_class": "window", "friendly_name": "Fenster Bad"}
    hass.states.async_set(WINDOW, "off", attrs)
    for minutes in (5, 6, 8, 10, 12, 7, 9, 11, 6, 20, 8, 9):
        freezer.tick(timedelta(hours=10))
        hass.states.async_set(WINDOW, "on", attrs)
        freezer.tick(timedelta(minutes=minutes))
        hass.states.async_set(WINDOW, "off", attrs)
    freezer.tick(timedelta(minutes=1))
    await async_wait_recording_done(hass)

    history = OpeningHistory(hass)
    await history.async_refresh([WINDOW], dt_util.utcnow())
    habit = history.habits[WINDOW]
    assert habit.count == 12
    assert habit.usual == timedelta(minutes=12)
    assert history.describe(WINDOW) == {
        "count": 12,
        "usual_minutes": 12,
        "limit_minutes": 22,
        "ready": True,
    }
    assert history.describe("binary_sensor.other") is None


async def test_without_recorder_nothing_is_learned(hass: HomeAssistant) -> None:
    """Without the recorder Nudoro keeps the fixed wait times."""
    assert "recorder" not in hass.config.components
    history = OpeningHistory(hass)
    await history.async_refresh([WINDOW], dt_util.utcnow())
    assert history.habits == {}


async def test_who_opened_it(
    recorder_mock: Recorder, hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """A person's or an automation's change is told apart from the device's."""
    freezer.move_to(START)
    hass.states.async_set(
        "person.ina", "home", {"user_id": "u-ina", "friendly_name": "Ina"}
    )
    run = Context(parent_id="trigger")
    hass.states.async_set(
        "automation.nachts_lueften",
        "on",
        {"friendly_name": "Nachts lüften"},
        context=run,
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        minor_version=5,
        options={CONF_SHADOW_MODE: True, CONF_DETECTORS: ["open_too_long"]},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    runtime = entry.runtime_data

    garage = {"device_class": "garage", "friendly_name": "Garagentor"}
    hass.states.async_set("cover.garage", "closed", garage)
    hass.states.async_set(
        "cover.garage", "opening", garage, context=Context(user_id="u-ina")
    )
    # The device reports "open" later, without the person's context.
    hass.states.async_set("cover.garage", "open", garage)
    roof = {"device_class": "window", "friendly_name": "Dachfenster"}
    hass.states.async_set("cover.dachfenster", "closed", roof)
    hass.states.async_set("cover.dachfenster", "open", roof, context=run)
    await hass.async_block_till_done()
    assert runtime._opened_by == {
        "cover.garage": ("person", "Ina"),
        "cover.dachfenster": ("automation", "Nachts lüften"),
    }

    freezer.tick(timedelta(hours=3))
    await runtime.async_evaluate()
    [finding] = runtime.store.open_findings()
    assert finding.entity_ids == ("cover.garage",)
    assert finding.reason_data["by"] == "Ina"

    hass.states.async_set("cover.garage", "closed", garage)
    await hass.async_block_till_done()
    assert "cover.garage" not in runtime._opened_by

    lookup = OriginLookup(hass)
    plain = hass.states.get("cover.garage")
    assert plain is not None
    assert lookup(plain) == ("device", None)
