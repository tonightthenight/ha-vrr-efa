"""Config flow tests."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.vrr_efa.api import Stop, VrrApiError
from custom_components.vrr_efa.const import DOMAIN

ESSEN = Stop(id="de:05113:9289", name="Essen, Hauptbahnhof", locality="Essen")
GE = Stop(id="de:05513:5613", name="Gelsenkirchen, Hbf", locality="Gelsenkirchen")

SEARCH = "custom_components.vrr_efa.config_flow.VrrApiClient.search_stops"
SETUP = "custom_components.vrr_efa.async_setup_entry"


async def test_departures_flow(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.MENU
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "departures"}
    )
    with patch(SEARCH, AsyncMock(return_value=[ESSEN])):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"search": "Essen Hbf"}
        )
    assert result["step_id"] == "departures_select"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"selection": ESSEN.id}
    )
    assert result["step_id"] == "departures_options"
    with patch(SETUP, return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                "limit": 8.0,
                "offset": 3.0,
                "lines": " S2, U11 ",
                "products": ["suburban", "subway"],
                "scan_interval": 60.0,
            },
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Essen, Hauptbahnhof"
    assert result["data"]["stop_id"] == ESSEN.id
    assert result["options"]["limit"] == 8
    assert result["options"]["lines"] == "S2, U11"


async def test_search_errors(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "departures"}
    )
    with patch(SEARCH, AsyncMock(return_value=[])):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"search": "xyz"}
        )
    assert result["errors"] == {"search": "no_stops"}
    with patch(SEARCH, AsyncMock(side_effect=VrrApiError("boom"))):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"search": "xyz"}
        )
    assert result["errors"] == {"base": "cannot_connect"}


async def test_connection_flow(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "origin"}
    )
    with patch(SEARCH, AsyncMock(return_value=[ESSEN])):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"search": "Essen Hbf"}
        )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"selection": ESSEN.id}
    )
    assert result["step_id"] == "destination"
    with patch(SEARCH, AsyncMock(return_value=[ESSEN, GE])):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"search": "Gelsenkirchen Hbf"}
        )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"selection": ESSEN.id}
    )
    assert result["errors"] == {"base": "same_stop"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"selection": GE.id}
    )
    assert result["step_id"] == "connection_options"
    with patch(SETUP, return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                "limit": 3,
                "offset": 5,
                "walk_time": 7,
                "max_changes": 2,
                "scan_interval": 120,
            },
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"]["walk_time"] == 7
    assert result["title"] == "Essen, Hauptbahnhof → Gelsenkirchen, Hbf"
    assert result["data"]["destination_id"] == GE.id
