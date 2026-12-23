import httpx
import pytest
import respx
from django.test import override_settings

from spotter_fuel_optimizer.services.geocoding_service import (
    Coordinates,
    GeocodingError,
    GeocodingProviderError,
    geocode_location,
    geocode_station_address,
)


BASE_URL = "https://geocoding.test"


@pytest.fixture
def geocoding_settings():
    with override_settings(
        GEOCODING_API_BASE_URL=BASE_URL,
        GEOCODING_API_TOKEN="test-token",
        GEOCODING_API_TIMEOUT_SECONDS=5,
    ):
        yield


@pytest.fixture
def geocoding_payload():
    return {
        "features": [
            {
                "geometry": {
                    "coordinates": [-97.7431, 30.2672]
                }
            }
        ]
    }


@respx.mock
def test_geocodes_station_address(
    geocoding_settings,
    geocoding_payload,
):
    route = respx.get(
        f"{BASE_URL}/forward"
    ).mock(
        return_value=httpx.Response(
            200,
            json=geocoding_payload,
        )
    )

    result = geocode_station_address(
        "123 Main Street",
        "Austin",
        "TX",
    )

    assert result == Coordinates(
        latitude=30.2672,
        longitude=-97.7431,
    )

    assert route.called
    assert route.calls[0].request.url.params["q"] == (
        "123 Main Street, Austin, TX, USA"
    )


@respx.mock
def test_address_not_found_raises_error(
    geocoding_settings,
):
    respx.get(
        f"{BASE_URL}/forward"
    ).mock(
        return_value=httpx.Response(
            200,
            json={"features": []},
        )
    )

    with pytest.raises(
        GeocodingError,
        match="could not be resolved",
    ):
        geocode_station_address(
            "Unknown Address",
            "Unknown City",
            "TX",
        )


@respx.mock
def test_provider_http_error_raises_error(
    geocoding_settings,
):
    respx.get(
        f"{BASE_URL}/forward"
    ).mock(
        return_value=httpx.Response(503)
    )

    with pytest.raises(
        GeocodingError,
        match="unsuccessful response",
    ):
        geocode_station_address(
            "123 Main Street",
            "Austin",
            "TX",
        )


@respx.mock
def test_invalid_coordinates_raise_error(
    geocoding_settings,
):
    respx.get(
        f"{BASE_URL}/forward"
    ).mock(
        return_value=httpx.Response(
            200,
            json={
                "features": [
                    {
                        "geometry": {
                            "coordinates": [200, 95]
                        }
                    }
                ]
            },
        )
    )

    with pytest.raises(
        GeocodingError,
        match="invalid coordinates",
    ):
        geocode_station_address(
            "123 Main Street",
            "Austin",
            "TX",
        )


def test_empty_address_raises_error():
    with pytest.raises(
        GeocodingError,
        match="empty",
    ):
        geocode_station_address("", "", "")


@respx.mock
def test_geocodes_user_location_with_us_country_filter(
    geocoding_settings,
    geocoding_payload,
):
    route = respx.get(
        f"{BASE_URL}/forward"
    ).mock(
        return_value=httpx.Response(
            200,
            json=geocoding_payload,
        )
    )

    result = geocode_location("Dallas, TX")

    assert result == Coordinates(
        latitude=30.2672,
        longitude=-97.7431,
    )

    assert route.called
    assert route.calls[0].request.url.params["country"] == "US"
    assert route.calls[0].request.url.params["q"] == (
        "Dallas, TX, USA"
    )


@respx.mock
def test_retries_timeout_then_succeeds(
    geocoding_settings,
    geocoding_payload,
    monkeypatch,
):
    from spotter_fuel_optimizer.services import geocoding_service

    monkeypatch.setattr(
        geocoding_service.time,
        "sleep",
        lambda _: None,
    )

    route = respx.get(
        f"{BASE_URL}/forward"
    ).mock(
        side_effect=[
            httpx.TimeoutException("Request timed out"),
            httpx.Response(
                200,
                json=geocoding_payload,
            ),
        ]
    )

    result = geocode_station_address(
        "123 Main Street",
        "Austin",
        "TX",
    )

    assert result == Coordinates(
        latitude=30.2672,
        longitude=-97.7431,
    )

    assert route.call_count == 2


@respx.mock
def test_retries_server_error_then_succeeds(
    geocoding_settings,
    geocoding_payload,
    monkeypatch,
):
    from spotter_fuel_optimizer.services import geocoding_service

    monkeypatch.setattr(
        geocoding_service.time,
        "sleep",
        lambda _: None,
    )

    route = respx.get(
        f"{BASE_URL}/forward"
    ).mock(
        side_effect=[
            httpx.Response(503),
            httpx.Response(
                200,
                json=geocoding_payload,
            ),
        ]
    )

    result = geocode_station_address(
        "123 Main Street",
        "Austin",
        "TX",
    )

    assert result == Coordinates(
        latitude=30.2672,
        longitude=-97.7431,
    )

    assert route.call_count == 2


@respx.mock
def test_retries_exhausted_raise_provider_error(
    geocoding_settings,
    monkeypatch,
):
    from spotter_fuel_optimizer.services import geocoding_service

    monkeypatch.setattr(
        geocoding_service.time,
        "sleep",
        lambda _: None,
    )

    route = respx.get(
        f"{BASE_URL}/forward"
    ).mock(
        return_value=httpx.Response(503)
    )

    with pytest.raises(
        GeocodingProviderError,
        match="unsuccessful response",
    ):
        geocode_station_address(
            "123 Main Street",
            "Austin",
            "TX",
        )

    assert route.call_count == 3


@respx.mock
def test_client_error_is_not_retried(
    geocoding_settings,
):
    route = respx.get(
        f"{BASE_URL}/forward"
    ).mock(
        return_value=httpx.Response(400)
    )

    with pytest.raises(
        GeocodingProviderError,
        match="unsuccessful response",
    ):
        geocode_station_address(
            "123 Main Street",
            "Austin",
            "TX",
        )

    assert route.call_count == 1
