"""Config flow for VRR EFA."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)

from .api import Stop, VrrApiClient, VrrApiError
from .const import (
    ALL_PRODUCTS,
    CONF_DESTINATION_ID,
    CONF_DESTINATION_NAME,
    CONF_ENTRY_TYPE,
    CONF_LIMIT,
    CONF_LINES,
    CONF_MAX_CHANGES,
    CONF_OFFSET,
    CONF_ORIGIN_ID,
    CONF_ORIGIN_NAME,
    CONF_PRODUCTS,
    CONF_SCAN_INTERVAL,
    CONF_SEARCH,
    CONF_SELECTION,
    CONF_STOP_ID,
    CONF_STOP_NAME,
    CONF_WALK_TIME,
    DEFAULT_LIMIT_CONNECTIONS,
    DEFAULT_LIMIT_DEPARTURES,
    DEFAULT_MAX_CHANGES,
    DEFAULT_OFFSET,
    DEFAULT_SCAN_CONNECTION,
    DEFAULT_SCAN_DEPARTURES,
    DOMAIN,
    ENTRY_TYPE_CONNECTION,
    ENTRY_TYPE_DEPARTURES,
    MAX_WALK_TIME,
    MIN_SCAN_INTERVAL,
)
from .coordinator import walk_time

_LOGGER = logging.getLogger(__name__)

_SEARCH_SCHEMA = vol.Schema({vol.Required(CONF_SEARCH): TextSelector()})


def _number(minimum: int, maximum: int, unit: str | None = None) -> NumberSelector:
    config = NumberSelectorConfig(
        min=minimum, max=maximum, step=1, mode=NumberSelectorMode.BOX
    )
    if unit:
        config["unit_of_measurement"] = unit
    return NumberSelector(config)


def departures_options_schema(defaults: dict[str, Any]) -> vol.Schema:
    """Options for a departure monitor."""
    return vol.Schema(
        {
            vol.Required(
                CONF_LIMIT, default=defaults.get(CONF_LIMIT, DEFAULT_LIMIT_DEPARTURES)
            ): _number(1, 40),
            vol.Required(
                CONF_OFFSET, default=defaults.get(CONF_OFFSET, DEFAULT_OFFSET)
            ): _number(0, 120, "min"),
            vol.Required(CONF_WALK_TIME, default=walk_time(defaults)): _number(
                0, MAX_WALK_TIME, "min"
            ),
            vol.Optional(
                CONF_LINES,
                description={"suggested_value": defaults.get(CONF_LINES, "")},
            ): TextSelector(),
            vol.Required(
                CONF_PRODUCTS, default=defaults.get(CONF_PRODUCTS, ALL_PRODUCTS)
            ): SelectSelector(
                SelectSelectorConfig(
                    options=ALL_PRODUCTS,
                    multiple=True,
                    mode=SelectSelectorMode.LIST,
                    translation_key=CONF_PRODUCTS,
                )
            ),
            vol.Required(
                CONF_SCAN_INTERVAL,
                default=defaults.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_DEPARTURES),
            ): _number(MIN_SCAN_INTERVAL, 3600, "s"),
        }
    )


def connection_options_schema(defaults: dict[str, Any]) -> vol.Schema:
    """Options for a connection."""
    return vol.Schema(
        {
            vol.Required(
                CONF_LIMIT, default=defaults.get(CONF_LIMIT, DEFAULT_LIMIT_CONNECTIONS)
            ): _number(1, 6),
            vol.Required(
                CONF_OFFSET, default=defaults.get(CONF_OFFSET, DEFAULT_OFFSET)
            ): _number(0, 240, "min"),
            vol.Required(CONF_WALK_TIME, default=walk_time(defaults)): _number(
                0, MAX_WALK_TIME, "min"
            ),
            vol.Required(
                CONF_MAX_CHANGES,
                default=defaults.get(CONF_MAX_CHANGES, DEFAULT_MAX_CHANGES),
            ): _number(0, DEFAULT_MAX_CHANGES),
            vol.Required(
                CONF_SCAN_INTERVAL,
                default=defaults.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_CONNECTION),
            ): _number(MIN_SCAN_INTERVAL, 3600, "s"),
        }
    )


def _clean_options(user_input: dict[str, Any]) -> dict[str, Any]:
    """Store numbers as int and drop empty line filters."""
    options: dict[str, Any] = {}
    for key, value in user_input.items():
        if isinstance(value, float):
            value = int(value)
        if key == CONF_LINES:
            value = (value or "").strip()
            if not value:
                continue
        options[key] = value
    if CONF_PRODUCTS in options and not options[CONF_PRODUCTS]:
        options[CONF_PRODUCTS] = list(ALL_PRODUCTS)
    return options


def _selection_schema(stops: list[Stop]) -> vol.Schema:
    options = [SelectOptionDict(value=stop.id, label=stop.name) for stop in stops]
    return vol.Schema(
        {
            vol.Required(CONF_SELECTION, default=stops[0].id): SelectSelector(
                SelectSelectorConfig(options=options, mode=SelectSelectorMode.LIST)
            )
        }
    )


class VrrEfaConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up a departure monitor or a connection."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialise flow state."""
        self._stops: list[Stop] = []
        self._data: dict[str, Any] = {}

    async def _search(self, term: str) -> tuple[list[Stop], dict[str, str]]:
        client = VrrApiClient(async_get_clientsession(self.hass))
        try:
            stops = await client.search_stops(term.strip())
        except VrrApiError as err:
            _LOGGER.debug("Stop search failed: %s", err)
            return [], {"base": "cannot_connect"}
        if not stops:
            return [], {CONF_SEARCH: "no_stops"}
        return stops[:15], {}

    def _stop_name(self, stop_id: str) -> str:
        return next((s.name for s in self._stops if s.id == stop_id), stop_id)

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let the user choose what to set up."""
        return self.async_show_menu(
            step_id="user", menu_options=["departures", "origin"]
        )

    # --- Departure monitor -------------------------------------------------

    async def async_step_departures(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Search the stop for a departure monitor."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._stops, errors = await self._search(user_input[CONF_SEARCH])
            if not errors:
                return await self.async_step_departures_select()
        return self.async_show_form(
            step_id="departures",
            data_schema=self.add_suggested_values_to_schema(
                _SEARCH_SCHEMA, user_input or {}
            ),
            errors=errors,
        )

    async def async_step_departures_select(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick one stop from the search result."""
        if user_input is not None:
            stop_id = user_input[CONF_SELECTION]
            self._data = {
                CONF_ENTRY_TYPE: ENTRY_TYPE_DEPARTURES,
                CONF_STOP_ID: stop_id,
                CONF_STOP_NAME: self._stop_name(stop_id),
            }
            return await self.async_step_departures_options()
        return self.async_show_form(
            step_id="departures_select", data_schema=_selection_schema(self._stops)
        )

    async def async_step_departures_options(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Filters for the departure monitor."""
        if user_input is not None:
            return self.async_create_entry(
                title=self._data[CONF_STOP_NAME],
                data=self._data,
                options=_clean_options(user_input),
            )
        return self.async_show_form(
            step_id="departures_options",
            data_schema=departures_options_schema({}),
            description_placeholders={"stop": self._data[CONF_STOP_NAME]},
        )

    # --- Connection ----------------------------------------------------------

    async def async_step_origin(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Search the start of a connection."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._stops, errors = await self._search(user_input[CONF_SEARCH])
            if not errors:
                return await self.async_step_origin_select()
        return self.async_show_form(
            step_id="origin",
            data_schema=self.add_suggested_values_to_schema(
                _SEARCH_SCHEMA, user_input or {}
            ),
            errors=errors,
        )

    async def async_step_origin_select(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick the start stop."""
        if user_input is not None:
            stop_id = user_input[CONF_SELECTION]
            self._data = {
                CONF_ENTRY_TYPE: ENTRY_TYPE_CONNECTION,
                CONF_ORIGIN_ID: stop_id,
                CONF_ORIGIN_NAME: self._stop_name(stop_id),
            }
            return await self.async_step_destination()
        return self.async_show_form(
            step_id="origin_select", data_schema=_selection_schema(self._stops)
        )

    async def async_step_destination(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Search the destination of a connection."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._stops, errors = await self._search(user_input[CONF_SEARCH])
            if not errors:
                return await self.async_step_destination_select()
        return self.async_show_form(
            step_id="destination",
            data_schema=self.add_suggested_values_to_schema(
                _SEARCH_SCHEMA, user_input or {}
            ),
            errors=errors,
            description_placeholders={"origin": self._data[CONF_ORIGIN_NAME]},
        )

    async def async_step_destination_select(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick the destination stop."""
        errors: dict[str, str] = {}
        if user_input is not None:
            stop_id = user_input[CONF_SELECTION]
            if stop_id == self._data[CONF_ORIGIN_ID]:
                errors["base"] = "same_stop"
            else:
                self._data[CONF_DESTINATION_ID] = stop_id
                self._data[CONF_DESTINATION_NAME] = self._stop_name(stop_id)
                await self.async_set_unique_id(
                    f"{self._data[CONF_ORIGIN_ID]}__{stop_id}"
                )
                self._abort_if_unique_id_configured()
                return await self.async_step_connection_options()
        return self.async_show_form(
            step_id="destination_select",
            data_schema=_selection_schema(self._stops),
            errors=errors,
        )

    async def async_step_connection_options(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Settings for the connection."""
        title = f"{self._data[CONF_ORIGIN_NAME]} → {self._data[CONF_DESTINATION_NAME]}"
        if user_input is not None:
            return self.async_create_entry(
                title=title, data=self._data, options=_clean_options(user_input)
            )
        return self.async_show_form(
            step_id="connection_options",
            data_schema=connection_options_schema({}),
            description_placeholders={"route": title},
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow."""
        return VrrEfaOptionsFlow()


class VrrEfaOptionsFlow(OptionsFlow):
    """Change filters and polling of an existing entry."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the options for this entry type."""
        if user_input is not None:
            return self.async_create_entry(data=_clean_options(user_input))
        options = dict(self.config_entry.options)
        if self.config_entry.data.get(CONF_ENTRY_TYPE) == ENTRY_TYPE_CONNECTION:
            schema = connection_options_schema(options)
        else:
            schema = departures_options_schema(options)
        return self.async_show_form(step_id="init", data_schema=schema)
