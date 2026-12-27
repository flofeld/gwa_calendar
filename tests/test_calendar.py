"""Tests for the calendar entities."""
from __future__ import annotations

from freezegun.api import FrozenDateTimeFactory
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from homeassistant.core import HomeAssistant


async def _get_events(hass: HomeAssistant, entity_id: str, start: str, end: str) -> list:
    response = await hass.services.async_call(
        "calendar",
        "get_events",
        {"start_date_time": start, "end_date_time": end},
        target={"entity_id": entity_id},
        blocking=True,
        return_response=True,
    )
    return response[entity_id]["events"]


async def test_events(
    hass: HomeAssistant,
    mock_api: AiohttpClientMocker,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Events are all-day events overlapping the requested range."""
    freezer.move_to("2027-01-14 08:00:00+01:00")
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    entity_id = "calendar.ackerstrasse_restmull_2_wo"
    # Collection day is today: calendar is on
    assert hass.states.get(entity_id).state == "on"

    events = await _get_events(hass, entity_id, "2027-01-01 00:00:00", "2027-02-01 00:00:00")
    assert [(e["start"], e["end"], e["summary"]) for e in events] == [
        ("2027-01-14", "2027-01-15", "Restmüll 2-wö."),
        ("2027-01-28", "2027-01-29", "Restmüll 2-wö."),
    ]

    # A range starting in the middle of a collection day still includes it
    events = await _get_events(hass, entity_id, "2027-01-14 12:00:00", "2027-01-20 00:00:00")
    assert [e["start"] for e in events] == ["2027-01-14"]

    # A range ending exactly at the start of a collection day excludes it
    events = await _get_events(hass, entity_id, "2027-01-20 00:00:00", "2027-01-28 00:00:00")
    assert events == []
