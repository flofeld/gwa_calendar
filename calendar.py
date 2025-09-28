"""Calendar platform for GWA Calendar integration."""
from __future__ import annotations

import logging
from datetime import datetime, date, timedelta
from typing import Any

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up GWA Calendar entities."""
    coordinator = hass.data[DOMAIN][config_entry.entry_id]
    
    entities = []
    
    # Wait for initial data
    if coordinator.data:
        for calendar_key, calendar_info in coordinator.data.items():
            entities.append(
                GWACalendarEntity(
                    coordinator,
                    config_entry,
                    calendar_key,
                    calendar_info,
                )
            )
    
    if entities:
        async_add_entities(entities)


class GWACalendarEntity(CoordinatorEntity, CalendarEntity):
    """Representation of a GWA Calendar entity."""
    
    def __init__(
        self,
        coordinator,
        config_entry: ConfigEntry,
        calendar_key: str,
        calendar_info: dict[str, Any],
    ) -> None:
        """Initialize the calendar entity."""
        super().__init__(coordinator)
        
        self._config_entry = config_entry
        self._calendar_key = calendar_key
        self._calendar_info = calendar_info
        
        self._attr_name = calendar_info["name"]
        self._attr_unique_id = f"{config_entry.entry_id}_{calendar_key}"
        
        # Set up device info
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, config_entry.entry_id)},
            name="GWA Calendar",
            manufacturer="GWA",
            model="Waste Collection Calendar",
        )
    
    @property
    def event(self) -> CalendarEvent | None:
        """Return the next upcoming event."""
        if not self.coordinator.data or self._calendar_key not in self.coordinator.data:
            return None
        
        today = date.today()
        upcoming_events = []
        
        for date_str in self.coordinator.data[self._calendar_key]["dates"]:
            try:
                event_date = datetime.strptime(date_str, "%Y-%m-%d").date()
                if event_date >= today:
                    upcoming_events.append(event_date)
            except ValueError:
                _LOGGER.warning("Invalid date format: %s", date_str)
                continue
        
        if not upcoming_events:
            return None
        
        # Get the earliest upcoming event
        next_date = min(upcoming_events)
        bin_name = self.coordinator.data[self._calendar_key]["bin_name"]  # Use actual bin name from API
        
        return CalendarEvent(
            start=next_date,
            end=next_date + timedelta(days=1),  # All-day event
            summary=bin_name,
            description=f"Collection day for {bin_name}",
        )
    
    async def async_get_events(
        self,
        hass: HomeAssistant,
        start_date: datetime,
        end_date: datetime,
    ) -> list[CalendarEvent]:
        """Return calendar events within a datetime range."""
        if not self.coordinator.data or self._calendar_key not in self.coordinator.data:
            return []
        
        events = []
        bin_name = self.coordinator.data[self._calendar_key]["bin_name"]  # Use actual bin name from API
        
        for date_str in self.coordinator.data[self._calendar_key]["dates"]:
            try:
                event_date = datetime.strptime(date_str, "%Y-%m-%d").date()
                
                # Check if event is within the requested range
                if start_date.date() <= event_date <= end_date.date():
                    events.append(
                        CalendarEvent(
                            start=event_date,
                            end=event_date + timedelta(days=1),  # All-day event
                            summary=bin_name,
                            description=f"Collection day for {bin_name}",
                        )
                    )
            except ValueError:
                _LOGGER.warning("Invalid date format: %s", date_str)
                continue
        
        # Sort events by date
        events.sort(key=lambda x: x.start)
        return events
    
    @property
    def available(self) -> bool:
        """Return if entity is available."""
        return (
            self.coordinator.last_update_success
            and self.coordinator.data is not None
            and self._calendar_key in self.coordinator.data
        )
    
    async def async_added_to_hass(self) -> None:
        """When entity is added to hass."""
        await super().async_added_to_hass()
        
        # Update calendar info when coordinator data changes
        self.async_on_remove(
            self.coordinator.async_add_listener(self._update_calendar_info)
        )
    
    def _update_calendar_info(self) -> None:
        """Update calendar info from coordinator data."""
        if (
            self.coordinator.data
            and self._calendar_key in self.coordinator.data
        ):
            self._calendar_info = self.coordinator.data[self._calendar_key]
            self._attr_name = self._calendar_info["name"]