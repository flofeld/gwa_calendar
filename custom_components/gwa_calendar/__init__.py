"""The GWA Calendar integration."""
from __future__ import annotations

import asyncio
import logging
import random
from datetime import datetime, timedelta
from typing import Any

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    DOMAIN,
    API_BASE_URL,
    UPDATE_INTERVAL_HOURS,
    UPDATE_INTERVAL_RANDOMIZATION_HOURS,
    CONF_CITY_ID,
    CONF_STREET_ID,
    CONF_SELECTED_BINS,
    STORAGE_VERSION,
    STORAGE_KEY,
)

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [Platform.CALENDAR, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up GWA Calendar from a config entry."""
    
    coordinator = GWADataUpdateCoordinator(hass, entry)
    
    # Load stored data first
    await coordinator._load_stored_data()
    
    # Perform initial data fetch
    await coordinator.async_config_entry_first_refresh()
    
    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = coordinator
    
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    if unload_ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        hass.data[DOMAIN].pop(entry.entry_id)
    
    return unload_ok


class GWADataUpdateCoordinator(DataUpdateCoordinator):
    """Class to manage fetching data from the GWA API."""
    
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize."""
        self.city_id = entry.data[CONF_CITY_ID]
        self.street_id = entry.data[CONF_STREET_ID]
        self.selected_bins = entry.data[CONF_SELECTED_BINS]
        self.entry = entry
        
        # Storage for persistent data
        self.store = Store(hass, STORAGE_VERSION, f"{STORAGE_KEY}_{entry.entry_id}")
        self.stored_data = {}
        self.street_name: str | None = None
        
        # Randomize update interval (24 hours +/- 2 hours)
        base_interval = UPDATE_INTERVAL_HOURS * 3600  # Convert to seconds
        randomization = UPDATE_INTERVAL_RANDOMIZATION_HOURS * 3600
        update_interval = timedelta(seconds=base_interval + random.randint(-randomization, randomization))
        
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=update_interval,
        )
    
    async def _load_stored_data(self) -> None:
        """Load stored data from disk."""
        self.stored_data = await self.store.async_load() or {}
        self.street_name = self.stored_data.get("street_name")
        _LOGGER.debug("Loaded stored data: %s", self.stored_data)
    
    async def _save_stored_data(self) -> None:
        """Save data to disk."""
        await self.store.async_save(self.stored_data)
        _LOGGER.debug("Saved data to storage")
    
    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch data from API."""
        try:
            async with asyncio.timeout(30):
                return await self._fetch_calendar_data()
        except Exception as err:
            # If API fails, use stored data if available
            if self.stored_data:
                _LOGGER.warning("API request failed, using stored data: %s", err)
                return self.stored_data.get("calendar_data", {})
            raise UpdateFailed(f"Error communicating with API: {err}")
    
    async def _fetch_calendar_data(self) -> dict[str, Any]:
        """Fetch calendar data from the API."""
        calendar_data = {}
        
        # First, get street and bin information for naming
        street_name = await self._get_street_name()
        bin_names = await self._get_bin_names()
        
        # Fetch collection dates for each selected bin
        async with aiohttp.ClientSession() as session:
            # Build fraktion parameters
            fraktion_params = "&".join([f"fraktion={bin_id}" for bin_id in self.selected_bins])
            url = f"{API_BASE_URL}/strassen/{self.street_id}/termine?{fraktion_params}"
            
            _LOGGER.debug("Fetching collection dates from: %s", url)
            
            async with session.get(url) as resp:
                resp.raise_for_status()
                api_data = await resp.json()
        
        # Check if data actually changed
        current_data_hash = hash(str(api_data))
        stored_hash = self.stored_data.get("data_hash")
        
        if stored_hash == current_data_hash and self.stored_data.get("calendar_data"):
            _LOGGER.debug("API data unchanged, using stored data")
            return self.stored_data["calendar_data"]
        
        # Process API response into calendar data
        for item in api_data:
            bezirk_id = item["bezirk"]["fraktionId"]
            if bezirk_id in self.selected_bins:
                bin_name = bin_names.get(bezirk_id, f"Bin {bezirk_id}")
                calendar_key = f"{street_name}_{bin_name}".lower().replace(" ", "_")
                
                if calendar_key not in calendar_data:
                    calendar_data[calendar_key] = {
                        "name": f"{street_name} {bin_name}",
                        "bin_id": bezirk_id,
                        "bin_name": bin_name,  # Store the actual bin name for events
                        "dates": []
                    }
                
                calendar_data[calendar_key]["dates"].append(item["datum"])
        
        # Store the new data
        self.stored_data = {
            "calendar_data": calendar_data,
            "data_hash": current_data_hash,
            "street_name": self.street_name,
            "last_updated": datetime.now().isoformat()
        }
        await self._save_stored_data()
        
        _LOGGER.info("Updated calendar data for %d bin types", len(calendar_data))
        return calendar_data
    
    async def _get_street_name(self) -> str:
        """Get the street name from the API."""
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    f"{API_BASE_URL}/orte/{self.city_id}/strassen?jahr={datetime.now().year}"
                ) as resp:
                    resp.raise_for_status()
                    streets_data = await resp.json()
                    
                    for street in streets_data:
                        if street["id"] == int(self.street_id):
                            self.street_name = street["name"]
                            return street["name"]
                            
            return f"Street {self.street_id}"
        except Exception as err:
            _LOGGER.error("Failed to fetch street name: %s", err)
            return f"Street {self.street_id}"
    
    async def _get_bin_names(self) -> dict[int, str]:
        """Get bin names from the API."""
        bin_names = {}
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(f"{API_BASE_URL}/fraktionen") as resp:
                    resp.raise_for_status()
                    bins_data = await resp.json()
                    
                    for bin_type in bins_data:
                        bin_names[bin_type["id"]] = bin_type["name"]
                        
        except Exception as err:
            _LOGGER.error("Failed to fetch bin names: %s", err)
            # Fallback names for common bin types
            bin_names = {
                0: "Restmüll",
                1: "Biomüll", 
                2: "Papier",
                3: "Gelber Sack",
                4: "Glas",
                5: "Sperrmüll",
                6: "Schadstoff"
            }
        
        return bin_names
