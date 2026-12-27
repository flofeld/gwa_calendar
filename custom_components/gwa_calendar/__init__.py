"""The GWA Calendar integration."""
from __future__ import annotations

import logging
import re

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store

from .api import GWAApiClient, GWAApiError
from .calendar import calendar_unique_id
from .const import CONF_STREET_ID, DOMAIN, LEGACY_STORAGE_KEY, STORAGE_VERSION
from .coordinator import GWAConfigEntry, GWADataUpdateCoordinator, storage_key

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [Platform.CALENDAR, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: GWAConfigEntry) -> bool:
    """Set up GWA Calendar from a config entry."""
    coordinator = GWADataUpdateCoordinator(hass, entry)
    await coordinator.async_load_stored_data()
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def _async_update_listener(hass: HomeAssistant, entry: GWAConfigEntry) -> None:
    """Reload the entry when the selected bins were changed in the options."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: GWAConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Delete the stored collection dates when the entry is removed."""
    await Store(hass, STORAGE_VERSION, storage_key(entry.entry_id)).async_remove()


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Migrate old config entries."""
    if entry.version > 2:
        # Downgraded from a future version
        return False

    if entry.version == 1:
        await _async_migrate_calendar_unique_ids(hass, entry)
        await Store(
            hass, STORAGE_VERSION, f"{LEGACY_STORAGE_KEY}_{entry.entry_id}"
        ).async_remove()

        unique_id = entry.unique_id
        street_id = str(entry.data[CONF_STREET_ID])
        if unique_id is None and not any(
            other.unique_id == street_id
            for other in hass.config_entries.async_entries(DOMAIN)
        ):
            unique_id = street_id

        hass.config_entries.async_update_entry(
            entry, version=2, minor_version=0, unique_id=unique_id
        )
        _LOGGER.info("Migrated GWA Calendar entry %s to version 2", entry.title)

    return True


def _slug(name: str) -> str:
    """Slugify a name the way version 1 built its calendar keys."""
    return name.lower().replace(" ", "_")


async def _async_migrate_calendar_unique_ids(
    hass: HomeAssistant, entry: ConfigEntry
) -> None:
    """Change calendar unique ids from '<street>_<bin name>' to the bin id.

    Version 1 built unique ids from the street and bin names, so a renamed bin
    type created new entities. The entity ids (and user customizations) are kept.
    """
    prefix = f"{entry.entry_id}_"
    new_prefix = calendar_unique_id(entry.entry_id, 0)[:-1]
    ent_reg = er.async_get(hass)
    to_migrate = [
        reg_entry
        for reg_entry in er.async_entries_for_config_entry(ent_reg, entry.entry_id)
        if reg_entry.domain == "calendar"
        and reg_entry.unique_id.startswith(prefix)
        and not reg_entry.unique_id.startswith(new_prefix)
    ]
    if not to_migrate:
        return

    # Version 1 stored the bin id of every calendar key
    legacy = await Store(
        hass, STORAGE_VERSION, f"{LEGACY_STORAGE_KEY}_{entry.entry_id}"
    ).async_load() or {}
    key_to_bin_id: dict[str, int] = {
        key: info["bin_id"]
        for key, info in legacy.get("calendar_data", {}).items()
        if isinstance(info, dict) and "bin_id" in info
    }

    bin_names: dict[int, str] | None = None
    for reg_entry in to_migrate:
        key = reg_entry.unique_id[len(prefix) :]
        bin_id = key_to_bin_id.get(key)

        if bin_id is None and (match := re.search(r"_bin_(\d+)$", key)):
            # Fallback name used when bin names could not be fetched
            bin_id = int(match.group(1))

        if bin_id is None:
            if bin_names is None:
                try:
                    api = GWAApiClient(async_get_clientsession(hass))
                    bin_names = {
                        b["id"]: b["name"] for b in await api.async_get_bin_types()
                    }
                except (GWAApiError, KeyError, TypeError) as err:
                    _LOGGER.warning("Could not fetch bin types for migration: %s", err)
                    bin_names = {}
            # Longest name first, so a longer name sharing a suffix wins
            for candidate_id, name in sorted(
                bin_names.items(), key=lambda item: -len(item[1])
            ):
                if key.endswith(f"_{_slug(name)}"):
                    bin_id = candidate_id
                    break

        if bin_id is None:
            _LOGGER.warning(
                "Could not migrate %s: bin type unknown", reg_entry.entity_id
            )
            continue

        new_unique_id = calendar_unique_id(entry.entry_id, bin_id)
        if ent_reg.async_get_entity_id("calendar", DOMAIN, new_unique_id):
            _LOGGER.warning(
                "Could not migrate %s: %s already exists",
                reg_entry.entity_id,
                new_unique_id,
            )
            continue
        _LOGGER.debug("Migrating %s to unique id %s", reg_entry.entity_id, new_unique_id)
        ent_reg.async_update_entity(reg_entry.entity_id, new_unique_id=new_unique_id)
