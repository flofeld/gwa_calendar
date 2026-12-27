"""Tests for the next collection sensors."""
from __future__ import annotations

from datetime import datetime

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from homeassistant.core import HomeAssistant

NEXT_BIN = "sensor.ackerstrasse_next_bin"
NEXT_DATE = "sensor.ackerstrasse_next_collection"


@pytest.mark.parametrize(
    ("now", "bin_state", "date_state", "days_until"),
    [
        ("2027-01-13 20:00:00+01:00", "Restmüll 2-wö.", "2027-01-14", 1),
        ("2027-01-14 10:59:00+01:00", "Restmüll 2-wö.", "2027-01-14", 0),
        ("2027-01-14 11:00:00+01:00", "Biotonne, Wertstofftonne", "2027-01-15", 1),
        ("2027-01-15 11:00:00+01:00", "Restmüll 2-wö.", "2027-01-28", 13),
        ("2027-01-29 11:00:00+01:00", "unknown", "unknown", None),
    ],
)
async def test_next_collection(
    hass: HomeAssistant,
    mock_api: AiohttpClientMocker,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    now: str,
    bin_state: str,
    date_state: str,
    days_until: int | None,
) -> None:
    """The sensors show the next collection until 11:00 on its day."""
    freezer.move_to(now)
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get(NEXT_BIN).state == bin_state
    assert hass.states.get(NEXT_DATE).state == date_state
    assert hass.states.get(NEXT_BIN).attributes.get("days_until") == days_until


async def test_switches_at_cutoff(
    hass: HomeAssistant,
    mock_api: AiohttpClientMocker,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """The sensors switch to the next collection at 11:00 without a refresh."""
    freezer.move_to("2027-01-14 10:59:00+01:00")
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(NEXT_BIN).state == "Restmüll 2-wö."

    freezer.move_to("2027-01-14 11:00:00+01:00")
    async_fire_time_changed(hass, datetime.fromisoformat("2027-01-14 11:00:00+01:00"))
    await hass.async_block_till_done()
    assert hass.states.get(NEXT_BIN).state == "Biotonne, Wertstofftonne"
    assert hass.states.get(NEXT_DATE).state == "2027-01-15"
