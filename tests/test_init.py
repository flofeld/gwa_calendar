"""Tests for setup, stored data fallback, migration and options."""
from __future__ import annotations

import aiohttp
from freezegun.api import FrozenDateTimeFactory
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.gwa_calendar.const import (
    API_BASE_URL,
    CONF_CITY_ID,
    CONF_SELECTED_BINS,
    CONF_STREET_ID,
    DOMAIN,
)
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .conftest import CITY_ID, ENTRY_ID, STREET_ID


async def test_setup_entry(
    hass: HomeAssistant,
    mock_api: AiohttpClientMocker,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """All selected bins get a calendar named after street and bin."""
    freezer.move_to("2027-01-13 12:00:00+01:00")
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.LOADED

    state = hass.states.get("calendar.ackerstrasse_biotonne")
    assert state is not None
    assert state.name == "Ackerstraße Biotonne"
    assert state.state == "off"
    assert state.attributes["start_time"] == "2027-01-15 00:00:00"

    assert hass.states.get("calendar.ackerstrasse_restmull_2_wo").attributes[
        "start_time"
    ] == "2027-01-14 00:00:00"

    entity_registry = er.async_get(hass)
    assert {
        entry.unique_id
        for entry in er.async_entries_for_config_entry(entity_registry, ENTRY_ID)
        if entry.domain == "calendar"
    } == {f"{ENTRY_ID}_bin_0", f"{ENTRY_ID}_bin_4", f"{ENTRY_ID}_bin_6"}

    assert await hass.config_entries.async_unload(config_entry.entry_id)


async def test_bin_without_dates_gets_calendar(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    config_entry: MockConfigEntry,
) -> None:
    """A selected bin with no dates (yet) still gets a calendar."""
    aioclient_mock.get(f"{API_BASE_URL}/orte/{CITY_ID}/strassen", json=[{"id": 1040496, "name": "Ackerstraße"}])
    aioclient_mock.get(f"{API_BASE_URL}/fraktionen", json=[{"id": 0, "name": "Restmüll 2-wö."}, {"id": 4, "name": "Biotonne"}, {"id": 6, "name": "Wertstofftonne"}])
    aioclient_mock.get(f"{API_BASE_URL}/strassen/{STREET_ID}/termine", json=[])
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get("calendar.ackerstrasse_wertstofftonne")
    assert state is not None
    assert state.state == "off"
    assert hass.states.get("sensor.ackerstrasse_next_bin").state == "unknown"


async def test_api_down_uses_stored_data(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    config_entry: MockConfigEntry,
    hass_storage: dict,
    freezer: FrozenDateTimeFactory,
) -> None:
    """When the API fails, the last fetched dates are used."""
    freezer.move_to("2027-01-13 12:00:00+01:00")
    hass_storage[f"{DOMAIN}_{ENTRY_ID}"] = {
        "version": 1,
        "minor_version": 1,
        "key": f"{DOMAIN}_{ENTRY_ID}",
        "data": {
            "street_name": "Ackerstraße",
            "bins": {
                "0": {"name": "Restmüll 2-wö.", "dates": ["2027-01-14"]},
                "4": {"name": "Biotonne", "dates": ["2027-01-15"]},
                "6": {"name": "Wertstofftonne", "dates": []},
            },
        },
    }
    aioclient_mock.get(f"{API_BASE_URL}/fraktionen", exc=aiohttp.ClientError())
    aioclient_mock.get(f"{API_BASE_URL}/strassen/{STREET_ID}/termine", exc=aiohttp.ClientError())
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert config_entry.state is ConfigEntryState.LOADED
    assert hass.states.get("sensor.ackerstrasse_next_bin").state == "Restmüll 2-wö."


async def test_api_down_without_stored_data_retries(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    config_entry: MockConfigEntry,
) -> None:
    """Without stored data, setup is retried later."""
    aioclient_mock.get(f"{API_BASE_URL}/fraktionen", exc=aiohttp.ClientError())
    aioclient_mock.get(f"{API_BASE_URL}/strassen/{STREET_ID}/termine", exc=TimeoutError())
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_migrate_v1(
    hass: HomeAssistant,
    mock_api: AiohttpClientMocker,
    hass_storage: dict,
) -> None:
    """Version 1 unique ids are migrated to bin ids, keeping the entity ids."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        entry_id=ENTRY_ID,
        title="GWA Calendar",
        version=1,
        data={CONF_CITY_ID: CITY_ID, CONF_STREET_ID: STREET_ID, CONF_SELECTED_BINS: [0, 4, 6]},
    )
    entry.add_to_hass(hass)
    hass_storage[f"gwa_calendar_data_{ENTRY_ID}"] = {
        "version": 1,
        "key": f"gwa_calendar_data_{ENTRY_ID}",
        "data": {
            "calendar_data": {
                "ackerstraße_restmüll_2-wö.": {"name": "Ackerstraße Restmüll 2-wö.", "bin_id": 0, "bin_name": "Restmüll 2-wö.", "dates": []},
            },
            "data_hash": 1,
        },
    }
    entity_registry = er.async_get(hass)
    # Known from the legacy storage
    restmuell = entity_registry.async_get_or_create(
        "calendar", DOMAIN, f"{ENTRY_ID}_ackerstraße_restmüll_2-wö.",
        config_entry=entry, suggested_object_id="ackerweg_restmull_2_wo",
    )
    # Not in storage: matched by the bin names from the API
    bio = entity_registry.async_get_or_create(
        "calendar", DOMAIN, f"{ENTRY_ID}_ackerstraße_biotonne",
        config_entry=entry, suggested_object_id="ackerweg_biotonne",
    )
    # Fallback names used when the names could not be fetched
    wert = entity_registry.async_get_or_create(
        "calendar", DOMAIN, f"{ENTRY_ID}_street_1040496_bin_6",
        config_entry=entry, suggested_object_id="ackerweg_wertstofftonne",
    )

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.version == 2
    assert entry.unique_id == STREET_ID
    assert f"gwa_calendar_data_{ENTRY_ID}" not in hass_storage
    for reg_entry, bin_id in ((restmuell, 0), (bio, 4), (wert, 6)):
        migrated = entity_registry.async_get(reg_entry.entity_id)
        assert migrated.unique_id == f"{ENTRY_ID}_bin_{bin_id}"
    # The old entity ids keep working, no duplicates were created
    assert hass.states.get("calendar.ackerweg_biotonne").name == "Ackerstraße Biotonne"
    assert len(hass.states.async_entity_ids("calendar")) == 3


async def test_options_change_bins(
    hass: HomeAssistant,
    mock_api: AiohttpClientMocker,
    config_entry: MockConfigEntry,
) -> None:
    """Changing the bins in the options adds and removes calendars."""
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(config_entry.entry_id)
    assert result["type"] == "form"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_SELECTED_BINS: []}
    )
    assert result["errors"] == {"base": "no_bins"}
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_SELECTED_BINS: ["0", "4"]}
    )
    assert result["type"] == "create_entry"
    await hass.async_block_till_done()

    assert config_entry.options == {CONF_SELECTED_BINS: [0, 4]}
    assert hass.states.get("calendar.ackerstrasse_biotonne") is not None
    assert hass.states.get("calendar.ackerstrasse_wertstofftonne") is None
    assert er.async_get(hass).async_get("calendar.ackerstrasse_wertstofftonne") is None
