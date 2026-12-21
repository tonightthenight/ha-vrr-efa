"""The VRR EFA (Fahrplanauskunft) integration."""

from __future__ import annotations

import logging
from pathlib import Path

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from .api import VrrApiClient
from .const import CARD_FILE, CARD_URL, CONF_ENTRY_TYPE, DOMAIN, ENTRY_TYPE_CONNECTION
from .coordinator import ConnectionCoordinator, DeparturesCoordinator

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type VrrConfigEntry = ConfigEntry[DeparturesCoordinator | ConnectionCoordinator]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the Lovelace card and load it in every dashboard."""
    await _async_register_card(hass)
    return True


async def _async_register_card(hass: HomeAssistant) -> None:
    if hass.http is None or "frontend" not in hass.config.components:
        return
    # Imported here: both integrations are only after_dependencies.
    from homeassistant.components.frontend import add_extra_js_url
    from homeassistant.components.http import StaticPathConfig

    integration = await async_get_integration(hass, DOMAIN)
    path = Path(__file__).parent / CARD_FILE
    try:
        await hass.http.async_register_static_paths(
            [StaticPathConfig(CARD_URL, str(path), cache_headers=False)]
        )
    except RuntimeError:
        # Already registered (integration reloaded).
        _LOGGER.debug("Card path %s already registered", CARD_URL)
    add_extra_js_url(hass, f"{CARD_URL}?v={integration.version}")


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
