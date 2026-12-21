from decimal import Decimal

import pytest
from django.test import override_settings

from spotter_fuel_optimizer.services.fuel_station_loader import FuelStation
from spotter_fuel_optimizer.services.fuel_station_route_matcher import (
    match_stations_to_route,
)
from spotter_fuel_optimizer.services.geocoded_station_loader import (
    GeocodedFuelStation,
)
from spotter_fuel_optimizer.services.geocoding_service import Coordinates
from spotter_fuel_optimizer.services.route_service import Route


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


@pytest.fixture
def geocoded_stations(stations):
    coordinates = {
        "1": Coordinates(30.25, -97.74),
        "2": Coordinates(30.25, -97.70),
        "3": Coordinates(30.25, -97.65),
    }

    return [
        GeocodedFuelStation(
            station=station,
            coordinates=coordinates[station.station_id],
        )
        for station in stations
    ]


@override_settings(
    FUEL_STATION_ROUTE_TOLERANCE_MILES=5,
)
def test_matches_stations_within_route_tolerance(
    geocoded_stations,
    route,
):
    result = match_stations_to_route(
        geocoded_stations,
        route,
    )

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

    geocoded_stations = [
        GeocodedFuelStation(
            station=station,
            coordinates=coordinates[station.station_id],
        )
        for station in stations
    ]

    result = match_stations_to_route(
        geocoded_stations,
        route,
    )

    matched_ids = {
        match.station.station_id
        for match in result.matches
    }

    assert matched_ids == {"1", "2"}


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

    geocoded_stations = [
        GeocodedFuelStation(
            station=station,
            coordinates=coordinates[station.station_id],
        )
        for station in stations
    ]

    result = match_stations_to_route(
        geocoded_stations,
        route,
    )

    assert [
        match.station.station_id
        for match in result.matches
    ] == ["3", "2", "1"]


def test_invalid_route_geometry_raises_error(
    geocoded_stations,
):
    route = Route(
        distance_miles=10,
        duration_seconds=100,
        geometry=[[-97.75, 30.25]],
    )

    with pytest.raises(
        ValueError,
        match="at least two points",
    ):
        match_stations_to_route(
            geocoded_stations,
            route,
        )
