"""Sensor platform for GWA Calendar integration."""
from __future__ import annotations

from datetime import date, datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import COLLECTION_CUTOFF, DOMAIN


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up GWA next collection sensors."""
    coordinator = hass.data[DOMAIN][config_entry.entry_id]
    async_add_entities(
        [
            GWANextBinSensor(coordinator, config_entry),
            GWANextCollectionDateSensor(coordinator, config_entry),
        ]
    )


def next_collection(
    data: dict[str, Any] | None, now: datetime
) -> tuple[date, list[str]] | None:
    """Return the next collection date and the bins collected on it.

    A collection day counts as upcoming until COLLECTION_CUTOFF (local time)
    on that day, as the bins have been emptied by then.
    """
    today = now.date()
    cutoff_passed = now.time() >= COLLECTION_CUTOFF
    bins_by_date: dict[date, set[str]] = {}

    for calendar_info in (data or {}).values():
        for date_str in calendar_info["dates"]:
            try:
                collection_date = date.fromisoformat(date_str)
            except ValueError:
                continue
            if collection_date > today or (
                collection_date == today and not cutoff_passed
            ):
                bins_by_date.setdefault(collection_date, set()).add(
                    calendar_info["bin_name"]
                )

    if not bins_by_date:
        return None
    next_date = min(bins_by_date)
    return next_date, sorted(bins_by_date[next_date])


class GWANextCollectionSensorBase(CoordinatorEntity, SensorEntity):
    """Base class for the next collection sensors."""

    _key: str
    _label: str

    def __init__(self, coordinator, config_entry: ConfigEntry) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        street_name = coordinator.street_name or "GWA"
        self._attr_name = f"{street_name} {self._label}"
        self._attr_unique_id = f"{config_entry.entry_id}_{self._key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, config_entry.entry_id)},
        )

    async def async_added_to_hass(self) -> None:
        """Refresh at midnight (days_until) and at the collection cutoff."""
        await super().async_added_to_hass()
        for hour, minute in ((0, 0), (COLLECTION_CUTOFF.hour, COLLECTION_CUTOFF.minute)):
            self.async_on_remove(
                async_track_time_change(
                    self.hass, self._handle_time_change, hour=hour, minute=minute, second=0
                )
            )

    @callback
    def _handle_time_change(self, _now: datetime) -> None:
        """Re-evaluate the next collection."""
        self.async_write_ha_state()

    def _next(self) -> tuple[date, list[str]] | None:
        return next_collection(self.coordinator.data, dt_util.now())

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the bins, date and days until the next collection."""
        if (upcoming := self._next()) is None:
            return None
        next_date, bins = upcoming
        return {
            "bins": bins,
            "date": next_date.isoformat(),
            "days_until": (next_date - dt_util.now().date()).days,
        }


class GWANextBinSensor(GWANextCollectionSensorBase):
    """Sensor showing which bin(s) are collected next."""

    _key = "next_bin"
    _label = "Next bin"
    _attr_icon = "mdi:trash-can"

    @property
    def native_value(self) -> str | None:
        """Return the next bin(s), comma separated."""
        if (upcoming := self._next()) is None:
            return None
        return ", ".join(upcoming[1])


class GWANextCollectionDateSensor(GWANextCollectionSensorBase):
    """Sensor showing the date of the next collection."""

    _key = "next_collection"
    _label = "Next collection"
    _attr_device_class = SensorDeviceClass.DATE

    @property
    def native_value(self) -> date | None:
        """Return the next collection date."""
        if (upcoming := self._next()) is None:
            return None
        return upcoming[0]
