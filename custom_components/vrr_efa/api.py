"""Small async client for the VRR EFA OpenService (rapidJSON).

This module has no Home Assistant dependency so it can be tested on its own.
"""

from __future__ import annotations

import asyncio
import html
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

import aiohttp

from .const import (
    API_VERSION,
    BASE_URL,
    FOOTPATH_CLASSES,
    PRODUCT_GROUPS,
    REQUEST_TIMEOUT,
    TIMEZONE,
)

_TZ = ZoneInfo(TIMEZONE)


class VrrApiError(Exception):
    """Raised when the EFA service cannot be reached or answers garbage."""


@dataclass(slots=True)
class Stop:
    """A stop as returned by the stop finder."""

    id: str
    name: str
    locality: str | None = None
    quality: int = 0


@dataclass(slots=True)
class Message:
    """A disruption or service notice attached to a departure or leg."""

    id: str
    type: str
    priority: str
    title: str
    text: str
    url: str | None = None
    valid_from: str | None = None
    valid_until: str | None = None

    def as_dict(self) -> dict[str, Any]:
        """Return a JSON friendly representation."""
        return {
            "id": self.id,
            "type": self.type,
            "priority": self.priority,
            "title": self.title,
            "text": self.text,
            "url": self.url,
            "valid_from": self.valid_from,
            "valid_until": self.valid_until,
        }


@dataclass(slots=True)
class Departure:
    """One departure from a stop."""

    line: str
    direction: str
    product: str
    product_class: int | None
    planned: datetime
    estimated: datetime | None
    platform: str | None
    planned_platform: str | None
    realtime: bool
    cancelled: bool
    operator: str | None = None
    infos: list[str] = field(default_factory=list)
    messages: list[Message] = field(default_factory=list)

    @property
    def time(self) -> datetime:
        """Best known departure time."""
        return self.estimated or self.planned

    @property
    def delay(self) -> int | None:
        """Delay in whole minutes, None without realtime data."""
        if self.estimated is None:
            return None
        return round((self.estimated - self.planned).total_seconds() / 60)

    def as_dict(self) -> dict[str, Any]:
        """Return a JSON friendly representation for state attributes."""
        return {
            "line": self.line,
            "direction": self.direction,
            "product": self.product,
            "product_group": product_group(self.product_class),
            "planned": self.planned.isoformat(),
            "estimated": self.estimated.isoformat() if self.estimated else None,
            "delay": self.delay,
            "platform": self.platform,
            "platform_changed": bool(
                self.platform
                and self.planned_platform
                and self.platform != self.planned_platform
            ),
            "realtime": self.realtime,
            "cancelled": self.cancelled,
            "infos": self.infos,
        }


@dataclass(slots=True)
class Leg:
    """One leg of a journey."""

    line: str | None
    direction: str | None
    product: str
    product_class: int | None
    origin: str
    destination: str
    departure_planned: datetime | None
    departure_estimated: datetime | None
    arrival_planned: datetime | None
    arrival_estimated: datetime | None
    departure_platform: str | None
    arrival_platform: str | None
    cancelled: bool
    is_footpath: bool
    messages: list[Message] = field(default_factory=list)

    @property
    def departure(self) -> datetime | None:
        """Best known departure."""
        return self.departure_estimated or self.departure_planned

    @property
    def arrival(self) -> datetime | None:
        """Best known arrival."""
        return self.arrival_estimated or self.arrival_planned

    def as_dict(self) -> dict[str, Any]:
        """Return a JSON friendly representation."""
        return {
            "line": self.line,
            "direction": self.direction,
            "product": self.product,
            "product_group": "footpath"
            if self.is_footpath
            else product_group(self.product_class),
            "origin": self.origin,
            "destination": self.destination,
            "departure_planned": _iso(self.departure_planned),
            "departure_estimated": _iso(self.departure_estimated),
            "arrival_planned": _iso(self.arrival_planned),
            "arrival_estimated": _iso(self.arrival_estimated),
            "departure_delay": _delay(self.departure_planned, self.departure_estimated),
            "arrival_delay": _delay(self.arrival_planned, self.arrival_estimated),
            "departure_platform": self.departure_platform,
            "arrival_platform": self.arrival_platform,
            "cancelled": self.cancelled,
            "footpath": self.is_footpath,
        }


@dataclass(slots=True)
class Journey:
    """A connection from origin to destination."""

    legs: list[Leg]
    interchanges: int

    @property
    def _transport_legs(self) -> list[Leg]:
        return [leg for leg in self.legs if not leg.is_footpath] or self.legs

    @property
    def departure_planned(self) -> datetime | None:
        """Planned departure of the first leg."""
        return self.legs[0].departure_planned if self.legs else None

    @property
    def departure(self) -> datetime | None:
        """Best known departure of the first leg."""
        return self.legs[0].departure if self.legs else None

    @property
    def arrival_planned(self) -> datetime | None:
        """Planned arrival of the last leg."""
        return self.legs[-1].arrival_planned if self.legs else None

    @property
    def arrival(self) -> datetime | None:
        """Best known arrival of the last leg."""
        return self.legs[-1].arrival if self.legs else None

    @property
    def departure_delay(self) -> int | None:
        """Delay of the first vehicle in minutes."""
        first = self._transport_legs[0]
        return _delay(first.departure_planned, first.departure_estimated)

    @property
    def arrival_delay(self) -> int | None:
        """Delay at the destination in minutes."""
        last = self._transport_legs[-1]
        return _delay(last.arrival_planned, last.arrival_estimated)

    @property
    def duration(self) -> int | None:
        """Travel time in minutes (best known times)."""
        if self.departure is None or self.arrival is None:
            return None
        return round((self.arrival - self.departure).total_seconds() / 60)

    @property
    def cancelled(self) -> bool:
        """True if any leg of the journey is cancelled."""
        return any(leg.cancelled for leg in self.legs)

    @property
    def messages(self) -> list[Message]:
        """Notices of all legs, without duplicates."""
        return unique_messages(m for leg in self.legs for m in leg.messages)

    @property
    def lines(self) -> list[str]:
        """Lines used, in order."""
        return [leg.line for leg in self.legs if leg.line and not leg.is_footpath]

    def as_dict(self) -> dict[str, Any]:
        """Return a JSON friendly representation."""
        return {
            "departure_planned": _iso(self.departure_planned),
            "departure": _iso(self.departure),
            "arrival_planned": _iso(self.arrival_planned),
            "arrival": _iso(self.arrival),
            "departure_delay": self.departure_delay,
            "arrival_delay": self.arrival_delay,
            "duration": self.duration,
            "interchanges": self.interchanges,
            "lines": self.lines,
            "cancelled": self.cancelled,
            "legs": [leg.as_dict() for leg in self.legs],
        }


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _delay(planned: datetime | None, estimated: datetime | None) -> int | None:
    if planned is None or estimated is None:
        return None
    return round((estimated - planned).total_seconds() / 60)


def parse_time(value: str | None) -> datetime | None:
    """Parse an EFA ISO timestamp (UTC, ending in Z)."""
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=_TZ)
    return parsed.astimezone(UTC)


def product_group(product_class: int | None) -> str:
    """Map an EFA product class to one of our transport groups."""
    for group, classes in PRODUCT_GROUPS.items():
        if product_class in classes:
            return group
    return "other"


def _is_cancelled(obj: dict[str, Any]) -> bool:
    if obj.get("isCancelled"):
        return True
    status = obj.get("realtimeStatus") or []
    return any("CANCEL" in str(s).upper() for s in status)


def _platform(location: dict[str, Any]) -> tuple[str | None, str | None]:
    props = location.get("properties") or {}
    platform = props.get("platformName") or props.get("platform")
    planned = props.get("plannedPlatformName") or platform
    return platform or None, planned or None


def _info_texts(obj: dict[str, Any]) -> list[str]:
    texts: list[str] = []
    for info in obj.get("infos") or []:
        for link in info.get("infoLinks") or []:
            text = link.get("subtitle") or link.get("title") or link.get("urlText")
            if text and text not in texts:
                texts.append(text)
    return texts


_TAG_RE = re.compile(r"<[^>]+>")
_SPACE_RE = re.compile(r"[ \t]+")


def _plain_text(value: str) -> str:
    """Turn the HTML snippets of EFA notices into plain text."""
    value = re.sub(r"(?i)<br\s*/?>|</p>", "\n", value)
    value = html.unescape(_TAG_RE.sub("", value))
    lines = (_SPACE_RE.sub(" ", line).strip() for line in value.splitlines())
    return "\n".join(line for line in lines if line)


def _validity(info: dict[str, Any]) -> tuple[str | None, str | None]:
    """Split '16/12/2026 11:21 - 22/12/2026 05:00' into ISO strings (local time)."""
    raw = (info.get("properties") or {}).get("incidentDateTime") or ""
    parts = [p.strip() for p in raw.split(" - ")]
    result: list[str | None] = []
    for part in (parts + [""])[:2]:
        try:
            local = datetime.strptime(part, "%d/%m/%Y %H:%M").replace(tzinfo=_TZ)
        except ValueError:
            result.append(None)
        else:
            result.append(local.isoformat())
    return result[0], result[1]


def parse_messages(obj: dict[str, Any]) -> list[Message]:
    """Parse the 'infos' of a stop event or journey leg."""
    messages: list[Message] = []
    for info in obj.get("infos") or []:
        links = info.get("infoLinks") or [{}]
        link = links[0]
        title = (
            link.get("subtitle") or link.get("title") or link.get("urlText") or ""
        ).strip()
        text = _plain_text(link.get("content") or link.get("htmlText") or "")
        if not title and not text:
            continue
        valid_from, valid_until = _validity(info)
        messages.append(
            Message(
                id=str(info.get("id") or title),
                type=str(
                    info.get("type")
                    or (info.get("properties") or {}).get("infoType")
                    or "info"
                ),
                priority=str(info.get("priority") or "normal"),
                title=title or text.split("\n", 1)[0],
                text=text or title,
                url=link.get("url") or None,
                valid_from=valid_from,
                valid_until=valid_until,
            )
        )
    return messages


def unique_messages(messages: Iterable[Message]) -> list[Message]:
    """Drop repeated notices (the same notice is attached to many departures)."""
    seen: set[str] = set()
    result: list[Message] = []
    for msg in messages:
        if msg.id in seen:
            continue
        seen.add(msg.id)
        result.append(msg)
    return result


def _line_name(transportation: dict[str, Any]) -> str:
    if short := transportation.get("disassembledName"):
        return short
    number = transportation.get("number")
    name = transportation.get("name") or ""
    # Long distance trains only carry a bare number ("23") and a long name
    # ("ICE 23 InterCityExpress"): use "ICE 23".
    if number and name:
        prefix = name.split(number, 1)[0].strip()
        if prefix and " " not in prefix:
            return f"{prefix} {number}"
    return number or name or "?"


def parse_stops(data: dict[str, Any]) -> list[Stop]:
    """Parse a XML_STOPFINDER_REQUEST answer."""
    stops: list[Stop] = []
    for loc in data.get("locations") or []:
        if loc.get("type") != "stop" or not loc.get("id"):
            continue
        stops.append(
            Stop(
                id=loc["id"],
                name=loc.get("name") or loc.get("disassembledName") or loc["id"],
                locality=(loc.get("parent") or {}).get("name"),
                quality=int(loc.get("matchQuality") or 0),
            )
        )
    stops.sort(key=lambda s: s.quality, reverse=True)
    return stops


def parse_departures(data: dict[str, Any]) -> list[Departure]:
    """Parse a XML_DM_REQUEST answer."""
    result: list[Departure] = []
    for event in data.get("stopEvents") or []:
        planned = parse_time(event.get("departureTimePlanned"))
        if planned is None:
            continue
        trans = event.get("transportation") or {}
        product = trans.get("product") or {}
        platform, planned_platform = _platform(event.get("location") or {})
        result.append(
            Departure(
                line=_line_name(trans),
                direction=(trans.get("destination") or {}).get("name") or "",
                product=product.get("name") or "",
                product_class=product.get("class"),
                planned=planned,
                estimated=parse_time(event.get("departureTimeEstimated")),
                platform=platform,
                planned_platform=planned_platform,
                realtime=bool(event.get("isRealtimeControlled")),
                cancelled=_is_cancelled(event),
                operator=(trans.get("operator") or {}).get("name"),
                infos=_info_texts(event),
                messages=parse_messages(event),
            )
        )
    return result


def parse_journeys(data: dict[str, Any]) -> list[Journey]:
    """Parse a XML_TRIP_REQUEST2 answer."""
    journeys: list[Journey] = []
    for raw in data.get("journeys") or []:
        legs: list[Leg] = []
        for leg in raw.get("legs") or []:
            origin = leg.get("origin") or {}
            dest = leg.get("destination") or {}
            trans = leg.get("transportation") or {}
            product = trans.get("product") or {}
            pclass = product.get("class")
            footpath = pclass in FOOTPATH_CLASSES or not trans.get("name")
            legs.append(
                Leg(
                    line=None if footpath else _line_name(trans),
                    direction=(trans.get("destination") or {}).get("name"),
                    product=product.get("name") or "",
                    product_class=pclass,
                    origin=origin.get("name") or "",
                    destination=dest.get("name") or "",
                    departure_planned=parse_time(origin.get("departureTimePlanned")),
                    departure_estimated=parse_time(
                        origin.get("departureTimeEstimated")
                    ),
                    arrival_planned=parse_time(dest.get("arrivalTimePlanned")),
                    arrival_estimated=parse_time(dest.get("arrivalTimeEstimated")),
                    departure_platform=_platform(origin)[0],
                    arrival_platform=_platform(dest)[0],
                    cancelled=_is_cancelled(leg),
                    is_footpath=footpath,
                    messages=parse_messages(leg),
                )
            )
        if legs:
            journeys.append(
                Journey(legs=legs, interchanges=int(raw.get("interchanges") or 0))
            )
    return journeys


def _efa_datetime(when: datetime) -> dict[str, str]:
    local = when.astimezone(_TZ)
    return {"itdDate": local.strftime("%Y%m%d"), "itdTime": local.strftime("%H%M")}


class VrrApiClient:
    """Client for the VRR EFA OpenService."""

    def __init__(
        self, session: aiohttp.ClientSession, base_url: str = BASE_URL
    ) -> None:
        """Initialise with a shared aiohttp session."""
        self._session = session
        self._base_url = base_url.rstrip("/")

    async def _request(self, endpoint: str, params: dict[str, Any]) -> dict[str, Any]:
        query = {
            "outputFormat": "rapidJSON",
            "version": API_VERSION,
            "language": "de",
            **params,
        }
        url = f"{self._base_url}/{endpoint}"
        try:
            async with asyncio.timeout(REQUEST_TIMEOUT.total_seconds()):
                async with self._session.get(url, params=query) as resp:
                    resp.raise_for_status()
                    data = await resp.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise VrrApiError(f"{endpoint}: {err}") from err
        if not isinstance(data, dict):
            raise VrrApiError(f"{endpoint}: unexpected answer")
        return data

    async def search_stops(self, term: str) -> list[Stop]:
        """Find stops matching a free text such as 'Essen Hbf'."""
        data = await self._request(
            "XML_STOPFINDER_REQUEST",
            {"type_sf": "any", "name_sf": term, "anyObjFilter_sf": 2},
        )
        return parse_stops(data)

    async def departures(
        self, stop_id: str, limit: int = 10, when: datetime | None = None
    ) -> list[Departure]:
        """Get the next departures at a stop."""
        params: dict[str, Any] = {
            "type_dm": "any",
            "name_dm": stop_id,
            "mode": "direct",
            "useRealtime": 1,
            "limit": limit,
        }
        if when is not None:
            params |= _efa_datetime(when)
            params["itdTripDateTimeDepArr"] = "dep"
        return parse_departures(await self._request("XML_DM_REQUEST", params))

    async def journeys(
        self,
        origin_id: str,
        destination_id: str,
        count: int = 3,
        when: datetime | None = None,
        max_changes: int | None = None,
    ) -> list[Journey]:
        """Get connections from origin to destination."""
        params: dict[str, Any] = {
            "type_origin": "any",
            "name_origin": origin_id,
            "type_destination": "any",
            "name_destination": destination_id,
            "useRealtime": 1,
            "calcNumberOfTrips": count,
            "coordOutputFormat": "WGS84[dd.ddddd]",
            "itdTripDateTimeDepArr": "dep",
        }
        if when is not None:
            params |= _efa_datetime(when)
        if max_changes is not None:
            params["maxChanges"] = max_changes
        return parse_journeys(await self._request("XML_TRIP_REQUEST2", params))
