"""Client for the GWA (regioit abfallapp) REST API."""
from __future__ import annotations

import asyncio
from collections.abc import Iterable
from typing import Any

import aiohttp

from .const import API_BASE_URL, REQUEST_TIMEOUT


class GWAApiError(Exception):
    """Raised when the GWA API cannot be reached or returns an error."""


class GWAApiClient:
    """Thin wrapper around the GWA REST endpoints."""

    def __init__(self, session: aiohttp.ClientSession) -> None:
        """Initialize the client with a (shared) aiohttp session."""
        self._session = session

    async def _get(self, path: str, params: Any = None) -> Any:
        try:
            async with asyncio.timeout(REQUEST_TIMEOUT):
                async with self._session.get(
                    f"{API_BASE_URL}/{path}", params=params
                ) as resp:
                    resp.raise_for_status()
                    return await resp.json()
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise GWAApiError(f"Request to {path} failed: {err!r}") from err

    async def async_get_cities(self) -> list[dict[str, Any]]:
        """Return all cities: [{"id": int, "name": str}, ...]."""
        return await self._get("orte")

    async def async_get_streets(self, city_id: int | str) -> list[dict[str, Any]]:
        """Return all streets of a city: [{"id": int, "name": str, ...}, ...]."""
        return await self._get(f"orte/{city_id}/strassen")

    async def async_get_bin_types(self) -> list[dict[str, Any]]:
        """Return all bin types (fraktionen): [{"id": int, "name": str, ...}, ...]."""
        return await self._get("fraktionen")

    async def async_get_dates(
        self, street_id: int | str, bin_ids: Iterable[int]
    ) -> list[dict[str, Any]]:
        """Return collection dates of a street for the given bin types.

        Each item: {"datum": "YYYY-MM-DD", "bezirk": {"fraktionId": int, ...}, ...}
        """
        params = [("fraktion", str(bin_id)) for bin_id in bin_ids]
        return await self._get(f"strassen/{street_id}/termine", params=params)
