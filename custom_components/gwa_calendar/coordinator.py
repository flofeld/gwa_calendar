"""Data update coordinator for the GWA Calendar integration."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import date, timedelta
import logging
import random
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import GWAApiClient, GWAApiError
from .const import (
    CONF_CITY_ID,
    CONF_SELECTED_BINS,
    CONF_STREET_ID,
    DOMAIN,
    STORAGE_KEY,
    STORAGE_VERSION,
    UPDATE_INTERVAL_HOURS,
    UPDATE_INTERVAL_RANDOMIZATION_HOURS,
)

_LOGGER = logging.getLogger(__name__)

type GWAConfigEntry = ConfigEntry[GWADataUpdateCoordinator]


@dataclass
class BinSchedule:
    """Collection dates of one bin type."""

    bin_id: int
    name: str
    dates: list[date] = field(default_factory=list)


@dataclass
class GWAData:
    """All collection data of one configured street."""

    street_name: str
    bins: dict[int, BinSchedule]

    def as_dict(self) -> dict[str, Any]:
        """Serialize for storage (JSON keys must be strings)."""
        return {
            "street_name": self.street_name,
            "bins": {
                str(bin_id): {
                    "name": schedule.name,
                    "dates": [d.isoformat() for d in schedule.dates],
                }
                for bin_id, schedule in self.bins.items()
            },
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> GWAData:
        """Deserialize stored data."""
        return cls(
            street_name=data["street_name"],
            bins={
                int(bin_id): BinSchedule(
                    bin_id=int(bin_id),
                    name=info["name"],
                    dates=[date.fromisoformat(d) for d in info["dates"]],
                )
                for bin_id, info in data["bins"].items()
            },
        )


def storage_key(entry_id: str) -> str:
    """Return the storage key for a config entry."""
    return f"{STORAGE_KEY}_{entry_id}"


def selected_bins(entry: ConfigEntry) -> list[int]:
    """Return the selected bin ids; the options flow overrides the initial setup."""
    return [
        int(bin_id)
        for bin_id in entry.options.get(
            CONF_SELECTED_BINS, entry.data[CONF_SELECTED_BINS]
        )
    ]


class GWADataUpdateCoordinator(DataUpdateCoordinator[GWAData]):
    """Fetch collection dates once a day, fall back to stored data on errors."""

    config_entry: GWAConfigEntry

    def __init__(self, hass: HomeAssistant, entry: GWAConfigEntry) -> None:
        """Initialize."""
        self.city_id = entry.data[CONF_CITY_ID]
        self.street_id = entry.data[CONF_STREET_ID]
        self.selected_bins = selected_bins(entry)
        self.api = GWAApiClient(async_get_clientsession(hass))

        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, storage_key(entry.entry_id)
        )
        self._stored: GWAData | None = None

        # Randomize the daily update (24 hours +/- 2 hours) to spread API load
        randomization = UPDATE_INTERVAL_RANDOMIZATION_HOURS * 3600
        update_interval = timedelta(
            seconds=UPDATE_INTERVAL_HOURS * 3600
            + random.randint(-randomization, randomization)
        )

        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=update_interval,
        )

    async def async_load_stored_data(self) -> None:
        """Load the last successful fetch from disk (used when the API is down)."""
        stored = await self._store.async_load()
        if not stored:
            return
        try:
            data = GWAData.from_dict(stored)
        except (KeyError, TypeError, ValueError) as err:
            _LOGGER.warning("Ignoring invalid stored data: %s", err)
            return
        # Only keep bins that are still selected; add newly selected ones empty
        data.bins = {
            bin_id: data.bins.get(bin_id) or BinSchedule(bin_id, f"Bin {bin_id}")
            for bin_id in self.selected_bins
        }
        self._stored = data

    async def _async_update_data(self) -> GWAData:
        """Fetch data from the API."""
        try:
            data = await self._fetch()
        except (GWAApiError, KeyError, TypeError, ValueError) as err:
            if self._stored is not None:
                _LOGGER.warning("Updating from the GWA API failed, using stored data: %s", err)
                return self._stored
            raise UpdateFailed(f"Error communicating with the GWA API: {err}") from err

        self._stored = data
        await self._store.async_save(data.as_dict())
        _LOGGER.debug("Updated collection dates for %d bin types", len(data.bins))
        return data

    async def _fetch(self) -> GWAData:
        """Fetch street name, bin names and collection dates."""
        previous = self._stored

        bin_types, appointments = await asyncio.gather(
            self.api.async_get_bin_types(),
            self.api.async_get_dates(self.street_id, self.selected_bins),
        )

        # The street list is large and street names don't change: fetch it once
        if previous is not None:
            street_name = previous.street_name
        else:
            streets = await self.api.async_get_streets(self.city_id)
            street_name = next(
                (s["name"] for s in streets if str(s["id"]) == str(self.street_id)),
                f"Street {self.street_id}",
            )

        bin_names = {bin_type["id"]: bin_type["name"] for bin_type in bin_types}
        bins: dict[int, BinSchedule] = {}
        for bin_id in self.selected_bins:
            name = bin_names.get(bin_id)
            if name is None and previous is not None and bin_id in previous.bins:
                name = previous.bins[bin_id].name
            bins[bin_id] = BinSchedule(bin_id, name or f"Bin {bin_id}")

        for item in appointments:
            bin_id = item["bezirk"]["fraktionId"]
            if bin_id in bins:
                bins[bin_id].dates.append(date.fromisoformat(item["datum"]))

        for schedule in bins.values():
            schedule.dates = sorted(set(schedule.dates))

        return GWAData(street_name=street_name, bins=bins)
