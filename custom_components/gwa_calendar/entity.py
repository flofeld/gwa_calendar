"""Base entity for the GWA Calendar integration."""
from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import GWADataUpdateCoordinator


class GWAEntity(CoordinatorEntity[GWADataUpdateCoordinator]):
    """An entity belonging to one configured street (one device per street)."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: GWADataUpdateCoordinator) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.config_entry.entry_id)},
            name=coordinator.data.street_name,
            manufacturer="GWA Kreis Unna",
            model="Waste collection calendar",
            entry_type=DeviceEntryType.SERVICE,
        )
