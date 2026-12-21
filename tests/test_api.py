"""Parser tests against recorded VRR answers."""

from __future__ import annotations

from custom_components.vrr_efa.api import (
    parse_departures,
    parse_journeys,
    parse_stops,
    product_group,
)

from .conftest import load_fixture


def test_parse_stops() -> None:
    stops = parse_stops(load_fixture("stopfinder.json"))
    assert stops[0].id == "de:05113:9289"
    assert stops[0].name == "Essen, Hauptbahnhof"
    assert stops[0].locality == "Essen"


def test_parse_departures() -> None:
    deps = parse_departures(load_fixture("departures.json"))
    assert len(deps) == 25
    first = deps[0]
    assert first.line == "S6"
    assert first.direction == "Köln Worringen S-Bahn"
    assert first.delay == 10
    assert first.platform == "12"
    assert product_group(first.product_class) == "suburban"
    # entries without realtime data have no delay
    assert any(d.delay is None and not d.realtime for d in deps)
    # info texts are extracted
    assert any(d.infos for d in deps)
    assert all(d.planned.tzinfo is not None for d in deps)
    # long distance trains get their product prefix
    assert "ICE 23" in [d.line for d in deps]


def test_parse_journeys() -> None:
    journeys = parse_journeys(load_fixture("trip.json"))
    assert len(journeys) == 2
    first = journeys[0]
    assert first.legs[0].is_footpath
    assert first.lines == ["301", "U11"]
    assert first.interchanges == 1
    assert first.duration is not None and first.duration > 0
    data = first.as_dict()
    assert data["legs"][1]["line"] == "301"
