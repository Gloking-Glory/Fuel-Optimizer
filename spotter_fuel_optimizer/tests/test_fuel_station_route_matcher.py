from decimal import Decimal
from unittest.mock import patch

import pytest
from django.test import override_settings

from spotter_fuel_optimizer.services.fuel_station_loader import FuelStation
from spotter_fuel_optimizer.services.geocoding_service import (
    Coordinates,
    GeocodingError,
)
from spotter_fuel_optimizer.services.route_service import Route
from spotter_fuel_optimizer.services.fuel_station_route_matcher import (
    RouteStationMatchResult,
    match_stations_to_route,
)


@pytest.fixture
def route():
    return Route(
        distance_miles=100,
        duration_seconds=7200,
        geometry=[
            [-97.75, 30.25],
            [-97.70, 30.25],
            [-97.65, 30.25],
        ],
    )


@pytest.fixture
def stations():
    return [
        FuelStation(
            station_id="1",
            name="Station A",
            address="Address A",
            city="Austin",
            state="TX",
            rack_id="A",
            price_per_gallon=Decimal("3.10"),
        ),
        FuelStation(
            station_id="2",
            name="Station B",
            address="Address B",
            city="Austin",
            state="TX",
            rack_id="B",
            price_per_gallon=Decimal("3.20"),
        ),
        FuelStation(
            station_id="3",
            name="Station C",
            address="Address C",
            city="Austin",
            state="TX",
            rack_id="C",
            price_per_gallon=Decimal("3.30"),
        ),
    ]


@override_settings(
    FUEL_STATION_ROUTE_TOLERANCE_MILES=5,
)
def test_matches_stations_within_route_tolerance(
    stations,
    route,
):
    coordinates = {
        "1": Coordinates(30.25, -97.74),
        "2": Coordinates(30.25, -97.70),
        "3": Coordinates(30.25, -97.65),
    }

    with patch(
        "spotter_fuel_optimizer.services.fuel_station_route_matcher"
        ".geocode_station_address",
        side_effect=lambda address, city, state: coordinates[
            {"Address A": "1", "Address B": "2", "Address C": "3"}[address]
        ],
    ):
        result = match_stations_to_route(stations, route)

    assert isinstance(result, RouteStationMatchResult)
    assert len(result.matches) == 3
    assert result.unresolved_station_ids == ()


@override_settings(
    FUEL_STATION_ROUTE_TOLERANCE_MILES=5,
)
def test_excludes_station_outside_route_tolerance(
    stations,
    route,
):
    coordinates = {
        "1": Coordinates(30.25, -97.74),
        "2": Coordinates(30.25, -97.70),
        "3": Coordinates(30.35, -97.65),
    }

    with patch(
        "spotter_fuel_optimizer.services.fuel_station_route_matcher"
        ".geocode_station_address",
        side_effect=lambda address, city, state: coordinates[
            {"Address A": "1", "Address B": "2", "Address C": "3"}[address]
        ],
    ):
        result = match_stations_to_route(stations, route)

    assert len(result.matches) == 2


@override_settings(
    FUEL_STATION_ROUTE_TOLERANCE_MILES=5,
)
def test_matches_are_sorted_by_route_position(
    stations,
    route,
):
    coordinates = {
        "1": Coordinates(30.25, -97.65),
        "2": Coordinates(30.25, -97.70),
        "3": Coordinates(30.25, -97.74),
    }

    with patch(
        "spotter_fuel_optimizer.services.fuel_station_route_matcher"
        ".geocode_station_address",
        side_effect=lambda address, city, state: coordinates[
            {"Address A": "1", "Address B": "2", "Address C": "3"}[address]
        ],
    ):
        result = match_stations_to_route(stations, route)

    assert [
        match.station.station_id
        for match in result.matches
    ] == ["3", "2", "1"]


@override_settings(
    FUEL_STATION_ROUTE_TOLERANCE_MILES=5,
)
def test_unresolvable_station_is_reported(
    stations,
    route,
):
    def geocode(address, city, state):
        if address == "Address B":
            raise GeocodingError("Could not resolve address.")

        return Coordinates(30.25, -97.74)

    with patch(
        "spotter_fuel_optimizer.services.fuel_station_route_matcher"
        ".geocode_station_address",
        side_effect=geocode,
    ):
        result = match_stations_to_route(stations, route)

    assert len(result.matches) == 2
    assert result.unresolved_station_ids == ("2",)


def test_invalid_route_geometry_raises_error(stations):
    route = Route(
        distance_miles=10,
        duration_seconds=100,
        geometry=[[-97.75, 30.25]],
    )

    with pytest.raises(
        ValueError,
        match="at least two points",
    ):
        match_stations_to_route(stations, route)
