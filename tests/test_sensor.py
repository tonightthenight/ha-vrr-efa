"""Set up entries with recorded data and check the sensors."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.vrr_efa.api import parse_departures, parse_journeys
from custom_components.vrr_efa.const import DOMAIN

from .conftest import load_fixture

NOW = datetime(2026, 12, 21, 3, 52, tzinfo=UTC)


@pytest.mark.freeze_time(NOW)
async def test_departure_sensors(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Essen, Hauptbahnhof",
        data={
            "entry_type": "departures",
            "stop_id": "de:05113:9289",
            "stop_name": "Essen, Hauptbahnhof",
        },
        options={
            "limit": 3,
            "offset": 0,
            "lines": "u17, 101",
            "products": ["subway", "tram"],
        },
    )
    entry.add_to_hass(hass)
    deps = parse_departures(load_fixture("departures.json"))
    with patch(
        "custom_components.vrr_efa.api.VrrApiClient.departures", return_value=deps
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    states = [s for s in hass.states.async_all("sensor")]
    nxt = next(s for s in states if s.entity_id.endswith("next_departure"))
    assert nxt.attributes["line"] == "U17"
    assert [d["line"] for d in nxt.attributes["departures"]] == ["U17", "101", "U17"]
    assert nxt.state == "2026-12-21T03:53:00+00:00"


@pytest.mark.freeze_time(NOW)
async def test_connection_sensors(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="A → B",
        data={
            "entry_type": "connection",
            "origin_id": "de:05513:4662",
            "origin_name": "GE Buer Rathaus",
            "destination_id": "de:05113:9289",
            "destination_name": "Essen Hbf",
        },
        options={"limit": 3, "offset": 0, "max_changes": 9},
    )
    entry.add_to_hass(hass)
    journeys = parse_journeys(load_fixture("trip.json"))
    with patch(
        "custom_components.vrr_efa.api.VrrApiClient.journeys", return_value=journeys
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    states = {s.entity_id: s for s in hass.states.async_all("sensor")}
    nxt = next(s for k, s in states.items() if k.endswith("next_connection"))
    # The 03:45 journey lies in the past at NOW, so the 04:07 one is next.
    assert nxt.state == "2026-12-21T04:07:00+00:00"
    assert nxt.attributes["lines"] == ["302", "RE42"]
    dur = next(
        s
        for k, s in states.items()
        if k.endswith("fahrtdauer") or k.endswith("travel_time")
    )
    assert int(float(dur.state)) == 36
