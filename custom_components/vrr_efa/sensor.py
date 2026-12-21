"""Sensors for VRR EFA departures and connections."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.const import UnitOfTime
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from . import VrrConfigEntry
from .api import Departure, Journey, Message, unique_messages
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


def _message_list(items: list[Departure] | list[Journey]) -> list[dict[str, Any]]:
    """Notices of the shown departures/connections, with the lines they concern."""
    lines: dict[str, list[str]] = {}
    found: list[Message] = []
    for item in items:
        if isinstance(item, Journey):
            pairs = [(leg.line, m) for leg in item.legs for m in leg.messages]
        else:
            pairs = [(item.line, m) for m in item.messages]
        for line, msg in pairs:
            found.append(msg)
            known = lines.setdefault(msg.id, [])
            if line and line not in known:
                known.append(line)
    return [m.as_dict() | {"lines": lines[m.id]} for m in unique_messages(found)]


def _disruption_attrs(items: list[Any]) -> dict[str, Any]:
    messages = _message_list(items)
    return {
        "messages": messages,
        "titles": [m["title"] for m in messages],
        "cancelled": sum(1 for item in items if item.cancelled),
    }


DISRUPTIONS = VrrSensorDescription(
    key="disruptions",
    translation_key="disruptions",
    value_fn=lambda items: len(_message_list(items)),
    attrs_fn=_disruption_attrs,
)


@dataclass(frozen=True, kw_only=True)
class VrrLeaveDescription(SensorEntityDescription):
    """Sensor computed from the first departure you can still reach on foot."""

    value_fn: Callable[[datetime, datetime], datetime | int]


LEAVE_SENSORS: tuple[VrrLeaveDescription, ...] = (
    VrrLeaveDescription(
        key="leave_in",
        translation_key="leave_in",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        value_fn=lambda leave_at, now: max(
            0, int((leave_at - now).total_seconds() // 60)
        ),
    ),
    VrrLeaveDescription(
        key="leave_at",
        translation_key="leave_at",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda leave_at, now: leave_at,
    ),
)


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
    DISRUPTIONS,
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
    DISRUPTIONS,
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
    entities: list[SensorEntity] = [
        VrrSensor(coordinator, entry, description, device)
        for description in descriptions
    ]
    entities += [
        VrrLeaveSensor(coordinator, entry, description, device)
        for description in LEAVE_SENSORS
    ]
    async_add_entities(entities)


class VrrSensor(
    CoordinatorEntity[DeparturesCoordinator | ConnectionCoordinator], SensorEntity
):
    """A sensor fed by a VRR coordinator."""

    entity_description: VrrSensorDescription
    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION
    # The lists change every few minutes and would bloat the recorder database.
    _unrecorded_attributes = frozenset(
        {"departures", "connections", "messages", "titles"}
    )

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


def next_reachable(
    items: list[Departure] | list[Journey], now: datetime, walk_minutes: int
) -> tuple[Departure | Journey, datetime] | None:
    """Return the first not cancelled item you still reach, and when to leave."""
    for item in items:
        departure = item.time if isinstance(item, Departure) else item.departure
        if departure is None or item.cancelled:
            continue
        leave_at = departure - timedelta(minutes=walk_minutes)
        if leave_at >= now.replace(second=0, microsecond=0):
            return item, leave_at
    return None


class VrrLeaveSensor(
    CoordinatorEntity[DeparturesCoordinator | ConnectionCoordinator], SensorEntity
):
    """When to leave home to catch the next reachable departure.

    The value counts down every minute between two API updates.
    """

    entity_description: VrrLeaveDescription
    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION

    def __init__(
        self,
        coordinator: DeparturesCoordinator | ConnectionCoordinator,
        entry: VrrConfigEntry,
        description: VrrLeaveDescription,
        device: DeviceInfo,
    ) -> None:
        """Initialise the sensor."""
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = device
        self._unsub_tick: CALLBACK_TYPE | None = None

    async def async_added_to_hass(self) -> None:
        """Start the per-minute countdown."""
        await super().async_added_to_hass()
        self._unsub_tick = async_track_time_change(self.hass, self._tick, second=0)

    async def async_will_remove_from_hass(self) -> None:
        """Stop the countdown."""
        if self._unsub_tick:
            self._unsub_tick()
            self._unsub_tick = None
        await super().async_will_remove_from_hass()

    @callback
    def _tick(self, _now: datetime) -> None:
        self.async_write_ha_state()

    def _reachable(self) -> tuple[Departure | Journey, datetime] | None:
        return next_reachable(
            self.coordinator.upcoming, dt_util.utcnow(), self.coordinator.walk_time
        )

    @property
    def native_value(self) -> datetime | int | None:
        """Minutes until / time to leave."""
        if (found := self._reachable()) is None:
            return None
        return self.entity_description.value_fn(found[1], dt_util.utcnow())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Which departure the value refers to."""
        attrs: dict[str, Any] = {"walk_time": self.coordinator.walk_time}
        if (found := self._reachable()) is None:
            return attrs
        item, leave_at = found
        attrs["leave_at"] = leave_at.isoformat()
        if isinstance(item, Departure):
            attrs |= {
                "departure": item.time.isoformat(),
                "line": item.line,
                "direction": item.direction,
                "platform": item.platform,
                "delay": item.delay,
            }
        else:
            attrs |= {
                "departure": _iso(item.departure),
                "arrival": _iso(item.arrival),
                "lines": item.lines,
                "delay": item.departure_delay,
            }
        return attrs


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None
