import math
from dataclasses import dataclass
from decimal import Decimal

from django.conf import settings

from spotter_fuel_optimizer.services.fuel_station_route_matcher import (
    RouteStationMatch,
)


class FuelOptimizationError(Exception):
    """Raised when a feasible fuel plan cannot be found."""


@dataclass(frozen=True, slots=True)
class FuelStop:
    station: RouteStationMatch
    gallons_to_purchase: Decimal
    fuel_after_purchase_gallons: Decimal
    fuel_cost: Decimal


@dataclass(frozen=True, slots=True)
class FuelOptimizationResult:
    stops: tuple[FuelStop, ...]
    total_fuel_cost: Decimal
    starting_fuel_gallons: Decimal
    ending_fuel_gallons: Decimal
    total_distance_miles: float


def optimize_fuel_stops(
    route_distance_miles: float,
    stations: tuple[RouteStationMatch, ...],
) -> FuelOptimizationResult:
    tank_capacity = Decimal(str(settings.FUEL_TANK_CAPACITY_GALLONS))
    fuel_efficiency = Decimal(str(settings.FUEL_EFFICIENCY_MPG))
    starting_fuel = Decimal(str(settings.FUEL_INITIAL_GALLONS))

    if not math.isfinite(route_distance_miles) or route_distance_miles < 0:
        raise FuelOptimizationError(
            "Route distance must be finite and non-negative."
        )

    if tank_capacity <= 0 or fuel_efficiency <= 0:
        raise FuelOptimizationError(
            "Tank capacity and fuel efficiency must be positive."
        )

    if starting_fuel < 0 or starting_fuel > tank_capacity:
        raise FuelOptimizationError(
            "Initial fuel must be between zero and tank capacity."
        )

    ordered_stations = sorted(
        (
            station
            for station in stations
            if 0 < station.route_position_miles < route_distance_miles
        ),
        key=lambda station: station.route_position_miles,
    )

    for station in ordered_stations:
        if (
            not math.isfinite(station.route_position_miles)
            or station.route_position_miles < 0
            or station.station.price_per_gallon <= 0
        ):
            raise FuelOptimizationError(
                "Station positions and prices must be valid."
            )

    max_range = float(tank_capacity * fuel_efficiency)

    stops: list[FuelStop] = []
    total_cost = Decimal("0")
    current_position = 0.0
    current_fuel = starting_fuel

    while True:
        remaining_distance = route_distance_miles - current_position

        if remaining_distance <= float(current_fuel * fuel_efficiency):
            current_fuel -= Decimal(str(remaining_distance)) / fuel_efficiency
            break

        reachable = [
            station
            for station in ordered_stations
            if station.route_position_miles > current_position
            and station.route_position_miles - current_position <= max_range
        ]

        if not reachable:
            raise FuelOptimizationError(
                "No fuel station is reachable before running out of fuel."
            )

        # Select the first station we can reach with current fuel.
        next_station = next(
            (
                station
                for station in reachable
                if station.route_position_miles - current_position
                <= float(current_fuel * fuel_efficiency)
            ),
            None,
        )

        if next_station is None:
            raise FuelOptimizationError(
                "No fuel station is reachable with the available fuel."
            )

        distance_to_station = (
            next_station.route_position_miles - current_position
        )

        current_fuel -= Decimal(str(distance_to_station)) / fuel_efficiency
        current_position = next_station.route_position_miles

        remaining_distance = route_distance_miles - current_position

        if remaining_distance <= float(current_fuel * fuel_efficiency):
            continue

        # Find the nearest station cheaper than this one that is
        # reachable with a full tank.
        cheaper_stations = [
            station
            for station in ordered_stations
            if station.route_position_miles > current_position
            and station.route_position_miles - current_position <= max_range
            and station.station.price_per_gallon
            < next_station.station.price_per_gallon
        ]

        if cheaper_stations:
            target_station = min(
                cheaper_stations,
                key=lambda station: station.route_position_miles,
            )
            target_distance = (
                target_station.route_position_miles - current_position
            )
        else:
            # No cheaper station is reachable: fill enough to reach
            # the furthest feasible station or the destination.
            target_distance = min(max_range, remaining_distance)

        target_fuel = Decimal(str(target_distance)) / fuel_efficiency

        gallons_to_purchase = max(
            Decimal("0"),
            target_fuel - current_fuel,
        )

        if current_fuel + gallons_to_purchase > tank_capacity:
            raise FuelOptimizationError(
                "Required fuel exceeds tank capacity."
            )

        if gallons_to_purchase > 0:
            fuel_cost = (
                gallons_to_purchase
                * next_station.station.price_per_gallon
            )

            current_fuel += gallons_to_purchase
            total_cost += fuel_cost

            stops.append(
                FuelStop(
                    station=next_station,
                    gallons_to_purchase=gallons_to_purchase,
                    fuel_after_purchase_gallons=current_fuel,
                    fuel_cost=fuel_cost,
                )
            )

    return FuelOptimizationResult(
        stops=tuple(stops),
        total_fuel_cost=total_cost,
        starting_fuel_gallons=starting_fuel,
        ending_fuel_gallons=current_fuel,
        total_distance_miles=route_distance_miles,
    )
