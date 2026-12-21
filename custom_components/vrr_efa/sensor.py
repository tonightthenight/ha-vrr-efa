"""Sensors for VRR EFA departures and connections."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import VrrConfigEntry
from .api import Departure, Journey
from .const import (
    ATTRIBUTION,
    CONF_DESTINATION_NAME,
    CONF_ENTRY_TYPE,
    CONF_ORIGIN_NAME,
    CONF_STOP_NAME,
    DOMAIN,
    ENTRY_TYPE_CONNECTION,
)
from .coordinator import ConnectionCoordinator, DeparturesCoordinator

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class VrrSensorDescription(SensorEntityDescription):
    """Sensor description with value and attribute callbacks."""

    value_fn: Callable[[list[Any]], datetime | int | None]
    attrs_fn: Callable[[list[Any]], dict[str, Any]] | None = None


def _first(items: list[Any]) -> Any | None:
    return items[0] if items else None


def _departure_attrs(items: list[Departure]) -> dict[str, Any]:
    nxt: Departure | None = _first(items)
    attrs: dict[str, Any] = {
        "departures": [d.as_dict() for d in items],
    }
    if nxt is not None:
        attrs |= {
            "line": nxt.line,
            "direction": nxt.direction,
            "product": nxt.product,
            "planned": nxt.planned.isoformat(),
            "delay": nxt.delay,
            "platform": nxt.platform,
            "cancelled": nxt.cancelled,
            "realtime": nxt.realtime,
        }
    return attrs


def _connection_attrs(items: list[Journey]) -> dict[str, Any]:
    nxt: Journey | None = _first(items)
    attrs: dict[str, Any] = {"connections": [j.as_dict() for j in items]}
    if nxt is not None:
        first_leg = next((leg for leg in nxt.legs if not leg.is_footpath), None)
        attrs |= {
            "planned": nxt.departure_planned.isoformat()
            if nxt.departure_planned
            else None,
            "arrival": nxt.arrival.isoformat() if nxt.arrival else None,
            "delay": nxt.departure_delay,
            "arrival_delay": nxt.arrival_delay,
            "duration": nxt.duration,
            "interchanges": nxt.interchanges,
            "lines": nxt.lines,
            "platform": first_leg.departure_platform if first_leg else None,
            "cancelled": nxt.cancelled,
        }
    return attrs


DEPARTURE_SENSORS: tuple[VrrSensorDescription, ...] = (
    VrrSensorDescription(
        key="next_departure",
        translation_key="next_departure",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda items: d.time if (d := _first(items)) else None,
        attrs_fn=_departure_attrs,
    ),
    VrrSensorDescription(
        key="next_departure_delay",
        translation_key="next_departure_delay",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        value_fn=lambda items: d.delay if (d := _first(items)) else None,
    ),
)

CONNECTION_SENSORS: tuple[VrrSensorDescription, ...] = (
    VrrSensorDescription(
        key="next_connection",
        translation_key="next_connection",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda items: j.departure if (j := _first(items)) else None,
        attrs_fn=_connection_attrs,
    ),
    VrrSensorDescription(
        key="arrival",
        translation_key="arrival",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda items: j.arrival if (j := _first(items)) else None,
    ),
    VrrSensorDescription(
        key="delay",
        translation_key="delay",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        value_fn=lambda items: j.departure_delay if (j := _first(items)) else None,
    ),
    VrrSensorDescription(
        key="duration",
        translation_key="duration",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        value_fn=lambda items: j.duration if (j := _first(items)) else None,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VrrConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the sensors of one config entry."""
    coordinator = entry.runtime_data
    if entry.data.get(CONF_ENTRY_TYPE) == ENTRY_TYPE_CONNECTION:
        descriptions = CONNECTION_SENSORS
        model = "Verbindung"
        name = f"{entry.data[CONF_ORIGIN_NAME]} → {entry.data[CONF_DESTINATION_NAME]}"
    else:
        descriptions = DEPARTURE_SENSORS
        model = "Abfahrtsmonitor"
        name = entry.data[CONF_STOP_NAME]
    device = DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name=name,
        manufacturer="VRR",
        model=model,
        entry_type=DeviceEntryType.SERVICE,
    )
    async_add_entities(
        VrrSensor(coordinator, entry, description, device)
        for description in descriptions
    )


class VrrSensor(
    CoordinatorEntity[DeparturesCoordinator | ConnectionCoordinator], SensorEntity
):
    """A sensor fed by a VRR coordinator."""

    entity_description: VrrSensorDescription
    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION
    # The lists change every few minutes and would bloat the recorder database.
    _unrecorded_attributes = frozenset({"departures", "connections"})

    def __init__(
        self,
        coordinator: DeparturesCoordinator | ConnectionCoordinator,
        entry: VrrConfigEntry,
        description: VrrSensorDescription,
        device: DeviceInfo,
    ) -> None:
        """Initialise the sensor."""
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = device

    @property
    def native_value(self) -> datetime | int | None:
        """Return the sensor value."""
        return self.entity_description.value_fn(self.coordinator.data or [])

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return details of the next departures/connections."""
        if self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(self.coordinator.data or [])
