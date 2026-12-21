"""Set up entries with recorded data and check the sensors."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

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


def _state(hass: HomeAssistant, suffix: str):
    return next(
        s for s in hass.states.async_all("sensor") if s.entity_id.endswith(suffix)
    )


async def test_leave_sensors_count_down(hass: HomeAssistant, freezer) -> None:
    freezer.move_to(NOW)
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Essen, Hauptbahnhof",
        data={
            "entry_type": "departures",
            "stop_id": "de:05113:9289",
            "stop_name": "Essen, Hauptbahnhof",
        },
        options={"limit": 5, "offset": 0, "walk_time": 2, "lines": "101"},
    )
    entry.add_to_hass(hass)
    deps = parse_departures(load_fixture("departures.json"))
    with patch(
        "custom_components.vrr_efa.api.VrrApiClient.departures", return_value=deps
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        # 101 leaves at 03:55, the walk takes 2 minutes: leave at 03:53.
        leave_in = _state(hass, "leave_in")
        assert leave_in.state == "1"
        assert leave_in.attributes["line"] == "101"
        assert leave_in.attributes["walk_time"] == 2
        assert _state(hass, "leave_at").state == "2026-12-21T03:53:00+00:00"

        # One minute later: leave now.
        freezer.tick(timedelta(minutes=1))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
        assert _state(hass, "leave_in").state == "0"

        # Too late for the 03:55 one: the next 101 leaves 04:05:12.
        freezer.tick(timedelta(minutes=2))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
        assert _state(hass, "leave_in").state == "8"
        assert (
            _state(hass, "leave_in").attributes["departure"]
            == "2026-12-21T04:05:12+00:00"
        )


@pytest.mark.freeze_time(NOW)
async def test_disruption_sensor(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Essen, Hauptbahnhof",
        data={
            "entry_type": "departures",
            "stop_id": "de:05113:9289",
            "stop_name": "Essen, Hauptbahnhof",
        },
        options={"limit": 10, "offset": 0, "lines": "RE1, 166, SB16"},
    )
    entry.add_to_hass(hass)
    deps = parse_departures(load_fixture("departures.json"))
    with patch(
        "custom_components.vrr_efa.api.VrrApiClient.departures", return_value=deps
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    state = _state(hass, "disruptions")
    assert state.state == "3"
    messages = state.attributes["messages"]
    detour = next(m for m in messages if m["id"] == "VIA_65616")
    assert detour["lines"] == ["166"]
    assert state.attributes["titles"][0].startswith("Strecke von Bochum Hbf")
    assert state.attributes["cancelled"] == 0


@pytest.mark.freeze_time(NOW)
async def test_connection_extras(hass: HomeAssistant) -> None:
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
        # No walk_time stored: the lead time of 10 minutes is used.
        options={"limit": 3, "offset": 10, "max_changes": 9},
    )
    entry.add_to_hass(hass)
    journeys = parse_journeys(load_fixture("trip.json"))
    with patch(
        "custom_components.vrr_efa.api.VrrApiClient.journeys", return_value=journeys
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    assert _state(hass, "leave_at").state == "2026-12-21T03:57:00+00:00"
    assert _state(hass, "leave_in").state == "5"
    assert _state(hass, "leave_in").attributes["lines"] == ["302", "RE42"]
    assert _state(hass, "disruptions").state == "3"
