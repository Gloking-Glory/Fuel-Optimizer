from dataclasses import dataclass

from pyproj import Transformer
from shapely.geometry import LineString, Point

from django.conf import settings

from spotter_fuel_optimizer.services.fuel_station_loader import FuelStation
from spotter_fuel_optimizer.services.geocoding_service import (
    Coordinates,
    GeocodingError,
    geocode_station_address,
)
from spotter_fuel_optimizer.services.route_service import Route


METERS_PER_MILE = 1609.344


@dataclass(frozen=True, slots=True)
class RouteStationMatch:
    station: FuelStation
    coordinates: Coordinates
    distance_to_route_miles: float
    route_position_miles: float


@dataclass(frozen=True, slots=True)
class RouteStationMatchResult:
    matches: tuple[RouteStationMatch, ...]
    unresolved_station_ids: tuple[str, ...]


def _build_route_transformer(
    geometry: list[list[float]],
) -> Transformer:
    longitudes = [coordinate[0] for coordinate in geometry]
    latitudes = [coordinate[1] for coordinate in geometry]

    center_longitude = sum(longitudes) / len(longitudes)
    center_latitude = sum(latitudes) / len(latitudes)

    utm_zone = int((center_longitude + 180) / 6) + 1
    utm_zone = min(max(utm_zone, 1), 60)

    epsg_code = (
        32600 + utm_zone
        if center_latitude >= 0
        else 32700 + utm_zone
    )

    return Transformer.from_crs(
        "EPSG:4326",
        f"EPSG:{epsg_code}",
        always_xy=True,
    )


def match_stations_to_route(
    stations: list[FuelStation],
    route: Route,
) -> RouteStationMatchResult:
    if len(route.geometry) < 2:
        raise ValueError("Route geometry must contain at least two points.")

    route_transformer = _build_route_transformer(route.geometry)

    projected_route_coordinates = [
        route_transformer.transform(longitude, latitude)
        for longitude, latitude in route.geometry
    ]

    route_line = LineString(projected_route_coordinates)

    if route_line.is_empty or route_line.length <= 0:
        raise ValueError("Route geometry is invalid.")

    tolerance_miles = settings.FUEL_STATION_ROUTE_TOLERANCE_MILES
    tolerance_meters = tolerance_miles * METERS_PER_MILE

    matches = []
    unresolved_station_ids = []

    for station in stations:
        try:
            coordinates = geocode_station_address(
                station.address,
                station.city,
                station.state,
            )
        except GeocodingError:
            unresolved_station_ids.append(station.station_id)
            continue

        projected_station = Point(
            route_transformer.transform(
                coordinates.longitude,
                coordinates.latitude,
            )
        )

        distance_meters = route_line.distance(projected_station)

        if distance_meters > tolerance_meters:
            continue

        projected_position_meters = route_line.project(
            projected_station
        )

        route_position_miles = (
            projected_position_meters / route_line.length
        ) * route.distance_miles

        matches.append(
            RouteStationMatch(
                station=station,
                coordinates=coordinates,
                distance_to_route_miles=(
                    distance_meters / METERS_PER_MILE
                ),
                route_position_miles=route_position_miles,
            )
        )

    matches.sort(
        key=lambda match: match.route_position_miles
    )

    return RouteStationMatchResult(
        matches=tuple(matches),
        unresolved_station_ids=tuple(unresolved_station_ids),
    )
