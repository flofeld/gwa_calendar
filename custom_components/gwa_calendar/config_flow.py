import logging

import aiohttp
from datetime import datetime
import voluptuous as vol

from homeassistant import config_entries
from homeassistant.helpers.selector import SelectSelector

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

API_BASE_URL = "https://abfallapp.regioit.de/abfall-app-unna/rest"


class GWAConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle config flow for GWA Calendar."""

    VERSION = 1
    MINOR_VERSION = 0

    def __init__(self) -> None:
        """Initialize NextBus config flow."""
        self.data: dict[str, str] = {}

    async def async_step_user(self, user_input=None):
        """Step to select city."""
        errors = {}
        cities_list = []
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(f"{API_BASE_URL}/orte") as resp:
                    resp.raise_for_status()
                    cities_data = await resp.json()
                    cities_list = [(city["id"], city["name"]) for city in cities_data]

        except Exception as e:
            _LOGGER.error("Failed to retrieve cities: %s", e)
            errors["base"] = "cannot_connect"
            return self.async_show_form(
                step_id="city", data_schema=vol.Schema({}), errors=errors
            )

        if user_input is not None:
            city_id = user_input["city"]
            self.data["city_id"] = city_id
            return await self.async_step_street()

        city_options = {city[0]: city[1] for city in cities_list}
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required("city"): vol.In(city_options)}),
            errors=errors,
        )

    async def async_step_street(self, user_input=None):
        """Step to select the street."""
        errors = {}
        streets_list = []

        if user_input is not None:
            _LOGGER.debug("Street input: %s ", user_input)
            street_id = user_input["street"]
            self.data["street_id"] = street_id
            return await self.async_step_bins()

        city_id = self.data["city_id"]
        try:
            async with (
                aiohttp.ClientSession() as session,
                session.get(
                    f"{API_BASE_URL}/orte/{city_id}/strassen?jahr={datetime.now().year}"
                ) as resp,
            ):
                resp.raise_for_status()
                streets_data = await resp.json()
                # Convert API data to the required format for SelectSelector
                streets_list = [
                    {"value": str(street["id"]), "label": street["name"]}
                    for street in streets_data
                ]
                _LOGGER.debug("Converted street list: %s", streets_list)
        except Exception as e:
            _LOGGER.error("Failed to retrieve streets for city %s: %s", city_id, e)
            errors["base"] = "cannot_connect"
            return self.async_show_form(step_id="street", errors=errors)

        # Use SelectSelector instead of vol.In for correct ID/name mapping
        data_schema = vol.Schema(
            {
                vol.Required("street"): SelectSelector(
                    {
                        "options": streets_list,
                        "multiple": False,
                    }
                )
            }
        )

        return self.async_show_form(
            step_id="street",
            data_schema=data_schema,
            errors=errors,
        )

    async def async_step_bins(self, user_input=None):
        """Step to select the garbage bin types."""
        errors = {}
        bins_list = []

        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(f"{API_BASE_URL}/fraktionen") as resp:
                    resp.raise_for_status()
                    bins_data = await resp.json()
                    # Convert bin IDs to strings to match SelectSelector requirements
                    bins_list = [
                        {"value": str(bin_type["id"]), "label": bin_type["name"]}
                        for bin_type in bins_data
                    ]
                    _LOGGER.debug("Converted bins list: %s", bins_list)
        except Exception as e:
            _LOGGER.error("Failed to retrieve bin types: %s", e)
            errors["base"] = "cannot_connect"
            return self.async_show_form(
                step_id="bins", data_schema=vol.Schema({}), errors=errors
            )

        if user_input is not None:
            # Convert the selected bin IDs back to integers for storage if needed
            # or keep them as strings depending on your integration's requirements
            selected_bins = user_input.get("selected_bins", [])
            _LOGGER.debug("Selected bins: %s", selected_bins)

            # Store as list of integers (convert back from strings)
            self.data["selected_bins"] = [int(bin_id) for bin_id in selected_bins]

            # Or if you want to keep them as strings:
            # self.data["selected_bins"] = selected_bins

            return self.async_create_entry(
                title="GWA Calendar",
                data=self.data,
            )

        data_schema = vol.Schema(
            {
                vol.Required("selected_bins"): SelectSelector(
                    {
                        "options": bins_list,
                        "multiple": True,
                    }
                )
            }
        )

        return self.async_show_form(
            step_id="bins",
            data_schema=data_schema,
            errors=errors,
        )
