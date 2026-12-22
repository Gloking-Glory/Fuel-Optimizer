from dataclasses import dataclass
import math
import time

import httpx
from django.conf import settings


MAX_GEOCODING_ATTEMPTS = 3
RETRY_BACKOFF_SECONDS = 1


class GeocodingError(Exception):
    """Raised when a geocoding request cannot be completed."""


class GeocodingProviderError(GeocodingError):
    """Raised when the geocoding provider fails."""


@dataclass(frozen=True, slots=True)
class Coordinates:
    latitude: float
    longitude: float


def geocode_station_address(
    address: str,
    city: str,
    state: str,
    country: str | None = None,
) -> Coordinates:
    """Resolve a station address into coordinates with transient-error retries."""

    station_details = (address, city, state)

    if not any(part and part.strip() for part in station_details):
        raise GeocodingError("Station address is empty.")

    query = ", ".join(
        part.strip()
        for part in (*station_details, "USA")
        if part and part.strip()
    )

    params = {
        "q": query,
        "access_token": settings.GEOCODING_API_TOKEN,
        "limit": 1,
        "autocomplete": "false",
    }

    if country:
        params["country"] = country

    for attempt in range(1, MAX_GEOCODING_ATTEMPTS + 1):
        try:
            response = httpx.get(
                f"{settings.GEOCODING_API_BASE_URL.rstrip('/')}/forward",
                params=params,
                timeout=settings.GEOCODING_API_TIMEOUT_SECONDS,
            )
            response.raise_for_status()
            data = response.json()

        except httpx.TimeoutException as exc:
            if attempt < MAX_GEOCODING_ATTEMPTS:
                time.sleep(RETRY_BACKOFF_SECONDS * attempt)
                continue

            raise GeocodingProviderError(
                "Geocoding provider request timed out after retries."
            ) from exc

        except httpx.HTTPStatusError as exc:
            status_code = exc.response.status_code

            if (
                status_code == 429 or 500 <= status_code <= 599
            ) and attempt < MAX_GEOCODING_ATTEMPTS:
                time.sleep(RETRY_BACKOFF_SECONDS * attempt)
                continue

            raise GeocodingProviderError(
                "Geocoding provider returned an unsuccessful response."
            ) from exc

        except httpx.RequestError as exc:
            if attempt < MAX_GEOCODING_ATTEMPTS:
                time.sleep(RETRY_BACKOFF_SECONDS * attempt)
                continue

            raise GeocodingProviderError(
                "Could not connect to the geocoding provider after retries."
            ) from exc

        except ValueError as exc:
            raise GeocodingProviderError(
                "Geocoding provider returned invalid JSON."
            ) from exc

        break

    try:
        features = data["features"]

        if not features:
            raise GeocodingError(
                "Station address could not be resolved."
            )

        longitude, latitude = features[0]["geometry"]["coordinates"]
        latitude = float(latitude)
        longitude = float(longitude)

    except GeocodingError:
        raise

    except (KeyError, TypeError, ValueError, IndexError) as exc:
        raise GeocodingProviderError(
            "Geocoding provider returned an invalid response."
        ) from exc

    if (
        not math.isfinite(latitude)
        or not math.isfinite(longitude)
        or not -90 <= latitude <= 90
        or not -180 <= longitude <= 180
    ):
        raise GeocodingProviderError(
            "Geocoding provider returned invalid coordinates."
        )

    return Coordinates(
        latitude=latitude,
        longitude=longitude,
    )


def geocode_location(location: str) -> Coordinates:
    """Resolve a US city or address into coordinates."""

    location = location.strip()

    if not location:
        raise GeocodingError("Location is empty.")

    return geocode_station_address(
        address=location,
        city="",
        state="",
        country="US",
    )
    