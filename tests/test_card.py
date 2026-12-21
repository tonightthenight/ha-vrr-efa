"""The Lovelace card is served and registered with the frontend."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

from custom_components.vrr_efa.const import CARD_URL, DOMAIN


async def test_card_registered(hass: HomeAssistant) -> None:
    hass.http = MagicMock()
    hass.http.async_register_static_paths = AsyncMock()
    hass.config.components.add("frontend")
    hass.config.components.add("http")
    urls = MagicMock()
    hass.data["frontend_extra_module_url"] = urls

    assert await async_setup_component(hass, DOMAIN, {})

    (configs,) = hass.http.async_register_static_paths.call_args.args
    assert configs[0].url_path == CARD_URL
    assert Path(configs[0].path).is_file()
    urls.add.assert_called_once_with(f"{CARD_URL}?v=0.2.0")


async def test_no_card_without_frontend(hass: HomeAssistant) -> None:
    hass.http = None
    assert await async_setup_component(hass, DOMAIN, {})
