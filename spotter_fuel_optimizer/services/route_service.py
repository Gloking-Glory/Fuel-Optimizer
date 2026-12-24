import math
import logging
from dataclasses import dataclass

import httpx
from django.conf import settings

logger = logging.getLogger(__name__)

class RouteCalculationError(Exception):
    """Raised when a route cannot be calculated or validated."""


@dataclass(frozen=True, slots=True)
class Route:
    distance_miles: float
    duration_seconds: float
    geometry: list[list[float]]


def _validate_coordinate(latitude: float, longitude: float) -> tuple[float, float]:
    """
    Validate and normalize a latitude/longitude pair.

    Returns:
        A tuple containing latitude and longitude as floats.
    """
    try:
        latitude = float(latitude)
        longitude = float(longitude)
    except (TypeError, ValueError, OverflowError) as exc:
        raise RouteCalculationError(
            "Route coordinates must be numeric."
        ) from exc

    if not math.isfinite(latitude) or not math.isfinite(longitude):
        raise RouteCalculationError(
            "Route coordinates must be finite numbers."
        )

    if not -90 <= latitude <= 90:
        raise RouteCalculationError(
            "Latitude must be between -90 and 90 degrees."
        )

    if not -180 <= longitude <= 180:
        raise RouteCalculationError(
            "Longitude must be between -180 and 180 degrees."
        )

    return latitude, longitude


def _parse_geometry(geometry_data: object) -> list[list[float]]:
    """
    Validate GeoJSON LineString geometry.

    Returns:
        A list of [longitude, latitude] coordinate pairs.
    """
    if not isinstance(geometry_data, dict):
        raise RouteCalculationError(
            "Routing provider returned invalid route geometry."
        )

    if geometry_data.get("type") != "LineString":
        raise RouteCalculationError(
            "Routing provider returned unsupported route geometry."
        )

    coordinates = geometry_data.get("coordinates")

    if not isinstance(coordinates, list):
        raise RouteCalculationError(
            "Routing provider returned invalid route coordinates."
        )

    geometry = []

    for coordinate in coordinates:
        if not isinstance(coordinate, (list, tuple)) or len(coordinate) < 2:
            raise RouteCalculationError(
                "Routing provider returned an invalid coordinate pair."
            )

        try:
            longitude = float(coordinate[0])
            latitude = float(coordinate[1])
        except (TypeError, ValueError, OverflowError) as exc:
            raise RouteCalculationError(
                "Routing provider returned non-numeric coordinates."
            ) from exc

        if not math.isfinite(longitude) or not math.isfinite(latitude):
            raise RouteCalculationError(
                "Routing provider returned non-finite coordinates."
            )

        if not -180 <= longitude <= 180 or not -90 <= latitude <= 90:
            raise RouteCalculationError(
                "Routing provider returned coordinates outside valid ranges."
            )

        geometry.append([longitude, latitude])

    if len(geometry) < 2:
        raise RouteCalculationError(
            "Routing provider returned an unusable route geometry."
        )

    return geometry


def calculate_route(
    origin_latitude: float,
    origin_longitude: float,
    destination_latitude: float,
    destination_longitude: float,
) -> Route:
    """
    Calculate a driving route using Valhalla.

    Requests the OSRM-compatible response format with GeoJSON geometry.

    Returns:
        Route distance in miles, duration in seconds, and geometry as
        [longitude, latitude] coordinate pairs.
    """
    origin_latitude, origin_longitude = _validate_coordinate(
        origin_latitude,
        origin_longitude,
    )

    destination_latitude, destination_longitude = _validate_coordinate(
        destination_latitude,
        destination_longitude,
    )

    locations = [
        {
            "lat": origin_latitude,
            "lon": origin_longitude,
            "type": "break",
        },
        {
            "lat": destination_latitude,
            "lon": destination_longitude,
            "type": "break",
        },
    ]

    payload = {
        "locations": locations,
        "costing": "auto",
        "units": "miles",
        "format": "osrm",
        "shape_format": "geojson",
    }

    base_url = settings.ROUTING_API_BASE_URL.rstrip("/")
    endpoint = f"{base_url}/route"

    try:
        response = httpx.post(
            endpoint,
            json=payload,
            timeout=settings.ROUTING_API_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        data = response.json()

    except httpx.TimeoutException as exc:
        raise RouteCalculationError(
            "Routing provider request timed out."
        ) from exc

    except httpx.HTTPStatusError as exc:
        logger.warning(
            "Routing provider HTTP error: status=%s response=%s",
            exc.response.status_code,
            exc.response.text[:1000],
        )

        raise RouteCalculationError(
            "Routing provider returned an unsuccessful response."
        ) from exc

    except httpx.RequestError as exc:
        raise RouteCalculationError(
            "Could not connect to the routing provider."
        ) from exc

    except ValueError as exc:
        raise RouteCalculationError(
            "Routing provider returned invalid JSON."
        ) from exc

    if not isinstance(data, dict):
        raise RouteCalculationError(
            "Routing provider returned an invalid response."
        )

    if data.get("code") not in (None, "Ok"):
        raise RouteCalculationError(
            "Routing provider could not calculate the requested route."
        )

    routes = data.get("routes")

    if not isinstance(routes, list) or not routes:
        raise RouteCalculationError(
            "Routing provider did not return any routes."
        )

    route_data = routes[0]

    if not isinstance(route_data, dict):
        raise RouteCalculationError(
            "Routing provider returned an invalid route structure."
        )

    try:
        distance_meters = float(route_data["distance"])
        duration_seconds = float(route_data["duration"])
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        raise RouteCalculationError(
            "Routing provider returned an invalid route summary."
        ) from exc

    if (
        not math.isfinite(distance_meters)
        or distance_meters <= 0
        or not math.isfinite(duration_seconds)
        or duration_seconds <= 0
    ):
        raise RouteCalculationError(
            "Routing provider returned an unusable route summary."
        )

    geometry = _parse_geometry(route_data.get("geometry"))

    distance_miles = distance_meters / 1609.344

    return Route(
        distance_miles=distance_miles,
        duration_seconds=duration_seconds,
        geometry=geometry,
    )
