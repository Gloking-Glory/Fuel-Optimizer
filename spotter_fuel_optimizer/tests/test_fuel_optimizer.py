from dataclasses import replace
from decimal import Decimal

import pytest
from django.test import override_settings

from spotter_fuel_optimizer.services.fuel_station_route_matcher import (
    RouteStationMatch,
)
from spotter_fuel_optimizer.services.geocoding_service import Coordinates
from spotter_fuel_optimizer.services.fuel_station_loader import FuelStation
from spotter_fuel_optimizer.services.fuel_optimizer import (
    FuelOptimizationError,
    optimize_fuel_stops,
)


@pytest.fixture
def matched_stations():
    def create_station(
        station_id: str,
        position: float,
        price: str,
    ) -> RouteStationMatch:
        station = FuelStation(
            station_id=station_id,
            name=f"Station {station_id}",
            address=f"Address {station_id}",
            city="Austin",
            state="TX",
            rack_id=station_id,
            price_per_gallon=Decimal(price),
        )

        return RouteStationMatch(
            station=station,
            coordinates=Coordinates(30.25, -97.74),
            distance_to_route_miles=0,
            route_position_miles=position,
        )

    return (
        create_station("A", 100, "3.50"),
        create_station("B", 200, "3.00"),
        create_station("C", 300, "3.25"),
        create_station("D", 400, "3.75"),
    )


@override_settings(
    FUEL_TANK_CAPACITY_GALLONS=50,
    FUEL_EFFICIENCY_MPG=10,
    FUEL_INITIAL_GALLONS=25,
)
def test_route_within_initial_fuel_range_needs_no_stops():
    result = optimize_fuel_stops(
        route_distance_miles=200,
        stations=(),
    )

    assert result.stops == ()
    assert result.total_fuel_cost == Decimal("0")
    assert result.starting_fuel_gallons == Decimal("25")
    assert result.ending_fuel_gallons == Decimal("5")


@override_settings(
    FUEL_TANK_CAPACITY_GALLONS=50,
    FUEL_EFFICIENCY_MPG=10,
    FUEL_INITIAL_GALLONS=25,
)
def test_optimizer_selects_reachable_station(
    matched_stations,
):
    result = optimize_fuel_stops(
        route_distance_miles=600,
        stations=matched_stations,
    )

    assert result.stops
    assert result.stops[0].station.station.station_id == "B"


@override_settings(
    FUEL_TANK_CAPACITY_GALLONS=50,
    FUEL_EFFICIENCY_MPG=10,
    FUEL_INITIAL_GALLONS=25,
)
def test_optimizer_never_exceeds_tank_capacity(
    matched_stations,
):
    result = optimize_fuel_stops(
        route_distance_miles=600,
        stations=matched_stations,
    )

    for stop in result.stops:
        assert stop.fuel_after_purchase_gallons <= Decimal("50")
        assert stop.gallons_to_purchase > 0


@override_settings(
    FUEL_TANK_CAPACITY_GALLONS=50,
    FUEL_EFFICIENCY_MPG=10,
    FUEL_INITIAL_GALLONS=25,
)
def test_optimizer_tracks_total_fuel_cost(
    matched_stations,
):
    result = optimize_fuel_stops(
        route_distance_miles=600,
        stations=matched_stations,
    )

    expected_cost = sum(
        (
            stop.gallons_to_purchase
            * stop.station.station.price_per_gallon
            for stop in result.stops
        ),
        Decimal("0"),
    )

    assert result.total_fuel_cost == expected_cost


@override_settings(
    FUEL_TANK_CAPACITY_GALLONS=50,
    FUEL_EFFICIENCY_MPG=10,
    FUEL_INITIAL_GALLONS=25,
)
def test_raises_error_when_no_station_is_reachable():
    with pytest.raises(
        FuelOptimizationError,
        match="No fuel station is reachable",
    ):
        optimize_fuel_stops(
            route_distance_miles=600,
            stations=(),
        )


@override_settings(
    FUEL_TANK_CAPACITY_GALLONS=50,
    FUEL_EFFICIENCY_MPG=10,
    FUEL_INITIAL_GALLONS=25,
)
def test_ignores_stations_after_destination(
    matched_stations,
):
    result = optimize_fuel_stops(
        route_distance_miles=200,
        stations=matched_stations,
    )

    assert result.stops == ()
    assert result.ending_fuel_gallons == Decimal("5")


@override_settings(
    FUEL_TANK_CAPACITY_GALLONS=50,
    FUEL_EFFICIENCY_MPG=10,
    FUEL_INITIAL_GALLONS=25,
)
def test_ending_fuel_never_becomes_negative(
    matched_stations,
):
    result = optimize_fuel_stops(
        route_distance_miles=600,
        stations=matched_stations,
    )

    assert result.ending_fuel_gallons >= Decimal("0")


@override_settings(
    FUEL_TANK_CAPACITY_GALLONS=50,
    FUEL_EFFICIENCY_MPG=10,
    FUEL_INITIAL_GALLONS=25,
)
def test_buys_only_enough_fuel_to_reach_destination(
    matched_stations,
):
    result = optimize_fuel_stops(
        route_distance_miles=600,
        stations=matched_stations,
    )

    assert result.total_fuel_cost == Decimal("105.000")
    assert result.ending_fuel_gallons == Decimal("0") 
    Decimal("0.0")
    assert len(result.stops) == 1
    assert result.stops[0].gallons_to_purchase == Decimal("35")


@override_settings(
    FUEL_TANK_CAPACITY_GALLONS=50,
    FUEL_EFFICIENCY_MPG=10,
    FUEL_INITIAL_GALLONS=25,
)
def test_optimizer_does_not_buy_fuel_at_expensive_station(
    matched_stations,
):
    result = optimize_fuel_stops(
        route_distance_miles=600,
        stations=matched_stations,
    )

    assert all(
        stop.station.station.station_id != "A"
        for stop in result.stops
    )


@pytest.mark.parametrize(
    "route_distance",
    [float("nan"), float("inf"), float("-inf"), -1],
)
def test_rejects_invalid_route_distance(route_distance):
    with pytest.raises(
        FuelOptimizationError,
        match="finite and non-negative",
    ):
        optimize_fuel_stops(route_distance, ())


@override_settings(
    FUEL_TANK_CAPACITY_GALLONS=50,
    FUEL_EFFICIENCY_MPG=10,
    FUEL_INITIAL_GALLONS=25,
)
def test_optimizer_uses_initial_fuel_before_purchasing(
    matched_stations,
):
    result = optimize_fuel_stops(
        route_distance_miles=600,
        stations=matched_stations,
    )

    assert result.stops
    assert result.stops[0].gallons_to_purchase > 0
    assert result.stops[0].fuel_after_purchase_gallons <= Decimal("50")


@override_settings(
    FUEL_TANK_CAPACITY_GALLONS=50,
    FUEL_EFFICIENCY_MPG=10,
    FUEL_INITIAL_GALLONS=25,
)
def test_optimizer_does_not_buy_fuel_when_destination_is_reachable():
    result = optimize_fuel_stops(
        route_distance_miles=200,
        stations=(),
    )

    assert result.total_fuel_cost == Decimal("0")
    assert result.ending_fuel_gallons == Decimal("5")
