from dataclasses import dataclass

from pyproj import Transformer
from shapely.geometry import LineString, Point
from shapely.strtree import STRtree

from django.conf import settings

from spotter_fuel_optimizer.services.fuel_station_loader import FuelStation
from spotter_fuel_optimizer.services.geocoding_service import Coordinates
from spotter_fuel_optimizer.services.geocoded_station_loader import (
    GeocodedFuelStation,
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
    unresolved_station_ids: tuple[str, ...] = ()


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
    stations: list[GeocodedFuelStation],
    route: Route,
) -> RouteStationMatchResult:
    if len(route.geometry) < 2:
        raise ValueError(
            "Route geometry must contain at least two points."
        )

    transformer = _build_route_transformer(route.geometry)

    projected_route = [
        transformer.transform(longitude, latitude)
        for longitude, latitude in route.geometry
    ]

    route_line = LineString(projected_route)

    if route_line.is_empty or route_line.length <= 0:
        raise ValueError("Route geometry is invalid.")

    tolerance_meters = (
        settings.FUEL_STATION_ROUTE_TOLERANCE_MILES
        * METERS_PER_MILE
    )

    projected_points = [
        Point(
            transformer.transform(
                station.coordinates.longitude,
                station.coordinates.latitude,
            )
        )
        for station in stations
    ]

    # Build a spatial index over the projected station points.
    # Query the route's tolerance buffer to avoid checking every
    # station against every route segment.
    tree = STRtree(projected_points)

    candidate_indices = tree.query(
        route_line.buffer(tolerance_meters)
    )

    matches = []

    for index in candidate_indices:
        index = int(index)

        station = stations[index]
        point = projected_points[index]

        distance_meters = route_line.distance(point)

        if distance_meters > tolerance_meters:
            continue

        projected_position_meters = route_line.project(point)

        route_position_miles = (
            projected_position_meters / route_line.length
        ) * route.distance_miles

        matches.append(
            RouteStationMatch(
                station=station.station,
                coordinates=station.coordinates,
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
        matches=tuple(matches)
    )
