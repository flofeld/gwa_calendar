"""Config flow for the GWA Calendar integration."""
from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .api import GWAApiClient, GWAApiError
from .const import CONF_CITY_ID, CONF_SELECTED_BINS, CONF_STREET_ID, DOMAIN
from .coordinator import selected_bins

_LOGGER = logging.getLogger(__name__)


def _select(options: list[SelectOptionDict], multiple: bool = False) -> SelectSelector:
    return SelectSelector(
        SelectSelectorConfig(
            options=options,
            multiple=multiple,
            mode=SelectSelectorMode.LIST if multiple else SelectSelectorMode.DROPDOWN,
        )
    )


def _options(items: list[dict[str, Any]], sort: bool = True) -> list[SelectOptionDict]:
    if sort:
        items = sorted(items, key=lambda item: item["name"])
    return [SelectOptionDict(value=str(item["id"]), label=item["name"]) for item in items]


async def _bins_schema(api: GWAApiClient) -> vol.Schema:
    bin_types = await api.async_get_bin_types()
    return vol.Schema(
        {
            vol.Required(CONF_SELECTED_BINS): _select(
                _options(bin_types, sort=False), multiple=True
            )
        }
    )


class GWAConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle config flow for GWA Calendar."""

    VERSION = 2
    MINOR_VERSION = 0

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._data: dict[str, Any] = {}
        self._city_names: dict[str, str] = {}
        self._street_names: dict[str, str] = {}

    @property
    def _api(self) -> GWAApiClient:
        return GWAApiClient(async_get_clientsession(self.hass))

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> GWAOptionsFlow:
        """Return the options flow."""
        return GWAOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step to select the city."""
        if user_input is not None:
            self._data[CONF_CITY_ID] = int(user_input[CONF_CITY_ID])
            return await self.async_step_street()

        try:
            cities = await self._api.async_get_cities()
        except GWAApiError as err:
            _LOGGER.error("Failed to retrieve cities: %s", err)
            return self.async_abort(reason="cannot_connect")

        self._city_names = {str(city["id"]): city["name"] for city in cities}
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_CITY_ID): _select(_options(cities))}),
        )

    async def async_step_street(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step to select the street."""
        if user_input is not None:
            street_id = str(user_input[CONF_STREET_ID])
            await self.async_set_unique_id(street_id)
            self._abort_if_unique_id_configured()
            self._data[CONF_STREET_ID] = street_id
            return await self.async_step_bins()

        city_id = self._data[CONF_CITY_ID]
        try:
            streets = await self._api.async_get_streets(city_id)
        except GWAApiError as err:
            _LOGGER.error("Failed to retrieve streets for city %s: %s", city_id, err)
            return self.async_abort(reason="cannot_connect")

        self._street_names = {str(street["id"]): street["name"] for street in streets}
        return self.async_show_form(
            step_id="street",
            data_schema=vol.Schema(
                {vol.Required(CONF_STREET_ID): _select(_options(streets))}
            ),
        )

    async def async_step_bins(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step to select the bin types."""
        errors: dict[str, str] = {}
        if user_input is not None:
            if bins := user_input.get(CONF_SELECTED_BINS):
                self._data[CONF_SELECTED_BINS] = [int(bin_id) for bin_id in bins]
                street = self._street_names.get(
                    self._data[CONF_STREET_ID], self._data[CONF_STREET_ID]
                )
                city = self._city_names.get(str(self._data[CONF_CITY_ID]))
                return self.async_create_entry(
                    title=f"{street} ({city})" if city else street,
                    data=self._data,
                )
            errors["base"] = "no_bins"

        try:
            schema = await _bins_schema(self._api)
        except GWAApiError as err:
            _LOGGER.error("Failed to retrieve bin types: %s", err)
            return self.async_abort(reason="cannot_connect")

        return self.async_show_form(step_id="bins", data_schema=schema, errors=errors)


class GWAOptionsFlow(OptionsFlow):
    """Change the selected bin types of an existing entry."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Select the bin types."""
        errors: dict[str, str] = {}
        if user_input is not None:
            if bins := user_input.get(CONF_SELECTED_BINS):
                return self.async_create_entry(
                    data={CONF_SELECTED_BINS: [int(bin_id) for bin_id in bins]}
                )
            errors["base"] = "no_bins"

        try:
            schema = await _bins_schema(
                GWAApiClient(async_get_clientsession(self.hass))
            )
        except GWAApiError as err:
            _LOGGER.error("Failed to retrieve bin types: %s", err)
            return self.async_abort(reason="cannot_connect")

        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                schema,
                {
                    CONF_SELECTED_BINS: [
                        str(bin_id) for bin_id in selected_bins(self.config_entry)
                    ]
                },
            ),
            errors=errors,
        )
