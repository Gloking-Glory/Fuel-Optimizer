import math

from dataclasses import dataclass

import httpx
from django.conf import settings


class RouteCalculationError(Exception):
    """Raised when a route cannot be calculated or validated."""


@dataclass(frozen=True, slots=True)
class Route:
    distance_miles: float
    duration_seconds: float
    geometry: list[list[float]]


def calculate_route(
    origin_latitude: float,
    origin_longitude: float,
    destination_latitude: float,
    destination_longitude: float,
) -> Route:
    """
    Calculate a driving route using Valhalla.

    Geometry is returned as [longitude, latitude] pairs,
    matching GeoJSON coordinate ordering.
    """
    locations = [
        {
            "lat": origin_latitude,
            "lon": origin_longitude,
        },
        {
            "lat": destination_latitude,
            "lon": destination_longitude,
        },
    ]

    payload = {
        "locations": locations,
        "costing": "auto",
        "units": "miles",
        "shape_format": "geojson",
    }

    try:
        response = httpx.post(
            f"{settings.ROUTING_API_BASE_URL.rstrip('/')}/route",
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

    try:
        trip = data["trip"]
        summary = trip["summary"]
        legs = trip["legs"]

        distance_miles = float(summary["length"])
        duration_seconds = float(summary["time"])

        geometry = []

        for leg in legs:
            coordinates = leg["shape"]["coordinates"]
            geometry.extend(coordinates)

    except (KeyError, TypeError, ValueError) as exc:
        raise RouteCalculationError(
            "Routing provider returned an invalid route structure."
        ) from exc

    if (
        not math.isfinite(distance_miles)
        or distance_miles <= 0
        or not math.isfinite(duration_seconds)
        or duration_seconds <= 0
        or len(geometry) < 2
    ):
        raise RouteCalculationError(
            "Routing provider returned an unusable route."
        )

    return Route(
        distance_miles=distance_miles,
        duration_seconds=duration_seconds,
        geometry=geometry,
    )
