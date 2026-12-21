"""The VRR EFA (Fahrplanauskunft) integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import VrrApiClient
from .const import CONF_ENTRY_TYPE, ENTRY_TYPE_CONNECTION
from .coordinator import ConnectionCoordinator, DeparturesCoordinator

PLATFORMS: list[Platform] = [Platform.SENSOR]

type VrrConfigEntry = ConfigEntry[DeparturesCoordinator | ConnectionCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: VrrConfigEntry) -> bool:
    """Set up a departure monitor or a connection from a config entry."""
    client = VrrApiClient(async_get_clientsession(hass))
    if entry.data.get(CONF_ENTRY_TYPE) == ENTRY_TYPE_CONNECTION:
        coordinator: DeparturesCoordinator | ConnectionCoordinator = (
            ConnectionCoordinator(hass, entry, client)
        )
    else:
        coordinator = DeparturesCoordinator(hass, entry, client)

    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload_on_update))
    return True


async def _async_reload_on_update(hass: HomeAssistant, entry: VrrConfigEntry) -> None:
    """Reload the entry when its options change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: VrrConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
