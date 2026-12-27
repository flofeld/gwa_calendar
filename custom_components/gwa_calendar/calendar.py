"""Calendar platform for GWA Calendar integration."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .coordinator import BinSchedule, GWAConfigEntry, GWADataUpdateCoordinator
from .entity import GWAEntity


def calendar_unique_id(entry_id: str, bin_id: int) -> str:
    """Return the unique id of the calendar of one bin type."""
    return f"{entry_id}_bin_{bin_id}"


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: GWAConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up one calendar per selected bin type."""
    coordinator = config_entry.runtime_data

    # Remove calendars of bin types that were deselected in the options
    wanted = {
        calendar_unique_id(config_entry.entry_id, bin_id)
        for bin_id in coordinator.selected_bins
    }
    prefix = calendar_unique_id(config_entry.entry_id, 0)[:-1]
    ent_reg = er.async_get(hass)
    for reg_entry in er.async_entries_for_config_entry(ent_reg, config_entry.entry_id):
        if (
            reg_entry.domain == "calendar"
            and reg_entry.unique_id.startswith(prefix)
            and reg_entry.unique_id not in wanted
        ):
            ent_reg.async_remove(reg_entry.entity_id)

    async_add_entities(
        GWACalendarEntity(coordinator, bin_id) for bin_id in coordinator.selected_bins
    )


def _event(schedule: BinSchedule, collection_date: date) -> CalendarEvent:
    return CalendarEvent(
        start=collection_date,
        end=collection_date + timedelta(days=1),
        summary=schedule.name,
        description=f"Collection day for {schedule.name}",
        uid=f"{DOMAIN}_{schedule.bin_id}_{collection_date.isoformat()}",
    )


class GWACalendarEntity(GWAEntity, CalendarEntity):
    """Calendar with the collection days of one bin type."""

    def __init__(self, coordinator: GWADataUpdateCoordinator, bin_id: int) -> None:
        """Initialize the calendar entity."""
        super().__init__(coordinator)
        self._bin_id = bin_id
        self._attr_unique_id = calendar_unique_id(
            coordinator.config_entry.entry_id, bin_id
        )

    @property
    def _schedule(self) -> BinSchedule | None:
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.bins.get(self._bin_id)

    @property
    def name(self) -> str:
        """Return the bin type name (the device name is the street)."""
        schedule = self._schedule
        return schedule.name if schedule else f"Bin {self._bin_id}"

    @property
    def available(self) -> bool:
        """Return if entity is available."""
        return super().available and self._schedule is not None

    @property
    def event(self) -> CalendarEvent | None:
        """Return the current or next upcoming collection day."""
        if (schedule := self._schedule) is None:
            return None
        today = dt_util.now().date()
        next_date = next((d for d in schedule.dates if d >= today), None)
        return _event(schedule, next_date) if next_date else None

    async def async_get_events(
        self,
        hass: HomeAssistant,
        start_date: datetime,
        end_date: datetime,
    ) -> list[CalendarEvent]:
        """Return collection days overlapping the requested time range."""
        if (schedule := self._schedule) is None:
            return []
        return [
            _event(schedule, collection_date)
            for collection_date in schedule.dates
            if dt_util.start_of_local_day(collection_date) < end_date
            and dt_util.start_of_local_day(collection_date + timedelta(days=1))
            > start_date
        ]
