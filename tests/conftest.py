"""Fixtures for GWA Calendar tests."""
from __future__ import annotations

from typing import Any

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.gwa_calendar.const import (
    API_BASE_URL,
    CONF_CITY_ID,
    CONF_SELECTED_BINS,
    CONF_STREET_ID,
    DOMAIN,
)
from homeassistant.core import HomeAssistant

ENTRY_ID = "01TESTENTRY"
CITY_ID = 1040494
STREET_ID = "1040496"

CITIES = [{"id": 1040494, "name": "Unna"}, {"id": 1037521, "name": "Bergkamen"}]
STREETS = [
    {"id": 1040507, "name": "Adalbert-Stifter-Straße"},
    {"id": 1040496, "name": "Ackerstraße"},
]
BIN_TYPES = [
    {"id": 0, "name": "Restmüll 2-wö."},
    {"id": 4, "name": "Biotonne"},
    {"id": 6, "name": "Wertstofftonne"},
]


def appointment(bin_id: int, datum: str) -> dict[str, Any]:
    """Return a collection date item as returned by the API."""
    return {
        "id": 1,
        "bezirk": {"id": 1, "name": "6", "gueltigAb": "2027-01-01", "fraktionId": bin_id},
        "datum": datum,
        "jahr": int(datum[:4]),
        "info": None,
    }


DATES = [
    appointment(0, "2027-01-14"),
    appointment(0, "2027-01-28"),
    appointment(4, "2027-01-15"),
    appointment(6, "2027-01-15"),
    appointment(6, "2027-01-29"),
]


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Enable loading the custom integration in all tests."""


@pytest.fixture(autouse=True)
async def berlin_time_zone(hass: HomeAssistant) -> None:
    """Use the time zone of Kreis Unna."""
    await hass.config.async_set_time_zone("Europe/Berlin")


@pytest.fixture
def mock_api(aioclient_mock: AiohttpClientMocker) -> AiohttpClientMocker:
    """Mock all GWA API endpoints."""
    aioclient_mock.get(f"{API_BASE_URL}/orte", json=CITIES)
    aioclient_mock.get(f"{API_BASE_URL}/orte/{CITY_ID}/strassen", json=STREETS)
    aioclient_mock.get(f"{API_BASE_URL}/fraktionen", json=BIN_TYPES)
    aioclient_mock.get(f"{API_BASE_URL}/strassen/{STREET_ID}/termine", json=DATES)
    return aioclient_mock


@pytest.fixture
def config_entry() -> MockConfigEntry:
    """Return a config entry for Ackerstraße with three bin types."""
    return MockConfigEntry(
        domain=DOMAIN,
        entry_id=ENTRY_ID,
        title="Ackerstraße (Unna)",
        unique_id=STREET_ID,
        version=2,
        data={CONF_CITY_ID: CITY_ID, CONF_STREET_ID: STREET_ID, CONF_SELECTED_BINS: [0, 4, 6]},
    )
