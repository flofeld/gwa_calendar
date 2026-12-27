"""Tests for the config flow."""
from __future__ import annotations

import aiohttp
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

from .conftest import CITY_ID, STREET_ID


async def test_full_flow(hass: HomeAssistant, mock_api: AiohttpClientMocker) -> None:
    """City, street and bins are selected and an entry is created."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["type"] == "form"
    assert result["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_CITY_ID: str(CITY_ID)}
    )
    assert result["step_id"] == "street"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_STREET_ID: STREET_ID}
    )
    assert result["step_id"] == "bins"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_SELECTED_BINS: []}
    )
    assert result["errors"] == {"base": "no_bins"}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_SELECTED_BINS: ["0", "4"]}
    )
    assert result["type"] == "create_entry"
    assert result["title"] == "Ackerstraße (Unna)"
    assert result["data"] == {
        CONF_CITY_ID: CITY_ID,
        CONF_STREET_ID: STREET_ID,
        CONF_SELECTED_BINS: [0, 4],
    }
    assert result["result"].unique_id == STREET_ID
    await hass.async_block_till_done()


async def test_street_already_configured(
    hass: HomeAssistant, mock_api: AiohttpClientMocker, config_entry: MockConfigEntry
) -> None:
    """The same street cannot be added twice."""
    config_entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_CITY_ID: str(CITY_ID)}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_STREET_ID: STREET_ID}
    )
    assert result["type"] == "abort"
    assert result["reason"] == "already_configured"


async def test_cannot_connect(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """The flow aborts when the API is unreachable."""
    aioclient_mock.get(f"{API_BASE_URL}/orte", exc=aiohttp.ClientError())
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["type"] == "abort"
    assert result["reason"] == "cannot_connect"
