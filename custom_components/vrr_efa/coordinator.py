"""Data update coordinators for VRR EFA."""

from __future__ import annotations

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import Departure, Journey, VrrApiClient, VrrApiError, product_group
from .const import (
    ALL_PRODUCTS,
    CONF_DESTINATION_ID,
    CONF_LIMIT,
    CONF_LINES,
    CONF_MAX_CHANGES,
    CONF_OFFSET,
    CONF_ORIGIN_ID,
    CONF_PRODUCTS,
    CONF_SCAN_INTERVAL,
    CONF_STOP_ID,
    DEFAULT_LIMIT_CONNECTIONS,
    DEFAULT_LIMIT_DEPARTURES,
    DEFAULT_MAX_CHANGES,
    DEFAULT_OFFSET,
    DEFAULT_SCAN_CONNECTION,
    DEFAULT_SCAN_DEPARTURES,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)

# The DM request is filtered locally, so ask for more than we show.
_DM_OVERFETCH = 4
_DM_MAX_FETCH = 80


def parse_lines(value: str | None) -> set[str]:
    """Turn '302, U11 ;S2' into {'302', 'U11', 'S2'} (upper case)."""
    if not value:
        return set()
    parts = value.replace(";", ",").split(",")
    return {p.strip().upper() for p in parts if p.strip()}


class DeparturesCoordinator(DataUpdateCoordinator[list[Departure]]):
    """Fetch departures for one stop."""

    config_entry: ConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, client: VrrApiClient
    ) -> None:
        """Set up the coordinator from a config entry."""
        opts = entry.options
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} departures {entry.data[CONF_STOP_ID]}",
            update_interval=timedelta(
                seconds=opts.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_DEPARTURES)
            ),
        )
        self.client = client
        self.stop_id: str = entry.data[CONF_STOP_ID]
        self.limit = int(opts.get(CONF_LIMIT, DEFAULT_LIMIT_DEPARTURES))
        self.offset = int(opts.get(CONF_OFFSET, DEFAULT_OFFSET))
        self.lines = parse_lines(opts.get(CONF_LINES))
        self.products = set(opts.get(CONF_PRODUCTS) or ALL_PRODUCTS)

    async def _async_update_data(self) -> list[Departure]:
        now = dt_util.utcnow()
        earliest = now + timedelta(minutes=self.offset)
        filtered = bool(self.lines) or self.products != set(ALL_PRODUCTS)
        fetch = (
            min(self.limit * _DM_OVERFETCH, _DM_MAX_FETCH) if filtered else self.limit
        )
        # Ask for departures from 'earliest' on; a few minutes early so that
        # delayed vehicles are still included.
        when = earliest - timedelta(minutes=5) if self.offset else None
        try:
            departures = await self.client.departures(
                self.stop_id, limit=fetch + 5, when=when
            )
        except VrrApiError as err:
            raise UpdateFailed(str(err)) from err

        result: list[Departure] = []
        for dep in departures:
            if dep.time < earliest:
                continue
            if self.lines and dep.line.upper() not in self.lines:
                continue
            if product_group(dep.product_class) not in self.products:
                continue
            result.append(dep)
        result.sort(key=lambda d: d.time)
        return result[: self.limit]


class ConnectionCoordinator(DataUpdateCoordinator[list[Journey]]):
    """Fetch connections between two stops."""

    config_entry: ConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, client: VrrApiClient
    ) -> None:
        """Set up the coordinator from a config entry."""
        opts = entry.options
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=(
                f"{DOMAIN} connection {entry.data[CONF_ORIGIN_ID]}"
                f"-{entry.data[CONF_DESTINATION_ID]}"
            ),
            update_interval=timedelta(
                seconds=opts.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_CONNECTION)
            ),
        )
        self.client = client
        self.origin_id: str = entry.data[CONF_ORIGIN_ID]
        self.destination_id: str = entry.data[CONF_DESTINATION_ID]
        self.limit = int(opts.get(CONF_LIMIT, DEFAULT_LIMIT_CONNECTIONS))
        self.offset = int(opts.get(CONF_OFFSET, DEFAULT_OFFSET))
        self.max_changes = int(opts.get(CONF_MAX_CHANGES, DEFAULT_MAX_CHANGES))

    async def _async_update_data(self) -> list[Journey]:
        earliest = dt_util.utcnow() + timedelta(minutes=self.offset)
        try:
            journeys = await self.client.journeys(
                self.origin_id,
                self.destination_id,
                count=self.limit + 2,
                when=earliest,
                max_changes=(
                    self.max_changes if self.max_changes < DEFAULT_MAX_CHANGES else None
                ),
            )
        except VrrApiError as err:
            raise UpdateFailed(str(err)) from err

        result = [
            j
            for j in journeys
            if j.departure is not None
            and j.departure >= earliest
            and j.interchanges <= self.max_changes
        ]
        result.sort(key=lambda j: j.departure)  # type: ignore[arg-type, return-value]
        return result[: self.limit]
