import json

import httpx
import pytest
import respx
from django.test import override_settings

from spotter_fuel_optimizer.services.route_service import (
    RouteCalculationError,
    calculate_route,
)


BASE_URL = "https://routing.example.com"


@pytest.fixture
def route_payload():
    return {
        "code": "Ok",
        "routes": [
            {
                "distance": 193931.2,
                "duration": 7200,
                "geometry": {
                    "type": "LineString",
                    "coordinates": [
                        [-96.8, 32.8],
                        [-97.0, 33.0],
                        [-97.2, 33.2],
                    ],
                },
            },
        ],
    }


@pytest.fixture
def route_settings():
    with override_settings(
        ROUTING_API_BASE_URL=BASE_URL,
        ROUTING_API_TIMEOUT_SECONDS=5,
    ):
        yield


@pytest.fixture
def route_coordinates():
    return {
        "origin_latitude": 32.8,
        "origin_longitude": -96.8,
        "destination_latitude": 33.2,
        "destination_longitude": -97.2,
    }


@respx.mock
def test_calculates_route_successfully(
    route_payload,
    route_settings,
    route_coordinates,
):
    route_response = respx.post(
        f"{BASE_URL}/route"
    ).mock(
        return_value=httpx.Response(
            200,
            json=route_payload,
        )
    )

    route = calculate_route(**route_coordinates)

    expected_distance_miles = 193931.2 / 1609.344

    assert route.distance_miles == pytest.approx(
        expected_distance_miles
    )
    assert route.duration_seconds == 7200
    assert route.geometry == [
        [-96.8, 32.8],
        [-97.0, 33.0],
        [-97.2, 33.2],
    ]

    assert route_response.called

    request_body = json.loads(
        route_response.calls[0].request.content
    )

    assert request_body["locations"] == [
        {
            "lat": 32.8,
            "lon": -96.8,
            "type": "break",
        },
        {
            "lat": 33.2,
            "lon": -97.2,
            "type": "break",
        },
    ]

    assert request_body["costing"] == "auto"
    assert request_body["units"] == "miles"
    assert request_body["format"] == "osrm"
    assert request_body["shape_format"] == "geojson"


@respx.mock
def test_provider_timeout_raises_route_error(
    route_settings,
    route_coordinates,
):
    respx.post(f"{BASE_URL}/route").mock(
        side_effect=httpx.TimeoutException(
            "Request timed out"
        )
    )

    with pytest.raises(
        RouteCalculationError,
        match="timed out",
    ):
        calculate_route(**route_coordinates)


@respx.mock
def test_provider_http_error_raises_route_error(
    route_settings,
    route_coordinates,
):
    respx.post(f"{BASE_URL}/route").mock(
        return_value=httpx.Response(503)
    )

    with pytest.raises(
        RouteCalculationError,
        match="unsuccessful response",
    ):
        calculate_route(**route_coordinates)


@respx.mock
def test_provider_distance_limit_error_is_rejected(
    route_settings,
    route_coordinates,
):
    respx.post(f"{BASE_URL}/route").mock(
        return_value=httpx.Response(
            400,
            json={
                "code": "DistanceExceeded",
                "message": "Path distance exceeds the max distance limit.",
            },
        )
    )

    with pytest.raises(RouteCalculationError):
        calculate_route(**route_coordinates)


@respx.mock
def test_invalid_provider_response_raises_route_error(
    route_settings,
    route_coordinates,
):
    respx.post(f"{BASE_URL}/route").mock(
        return_value=httpx.Response(
            200,
            json={"unexpected": "data"},
        )
    )

    with pytest.raises(
        RouteCalculationError,
        match="did not return any routes",
    ):
        calculate_route(**route_coordinates)


@respx.mock
def test_provider_non_ok_code_raises_route_error(
    route_payload,
    route_settings,
    route_coordinates,
):
    route_payload["code"] = "NoRoute"

    respx.post(f"{BASE_URL}/route").mock(
        return_value=httpx.Response(
            200,
            json=route_payload,
        )
    )

    with pytest.raises(RouteCalculationError):
        calculate_route(**route_coordinates)


@pytest.mark.parametrize(
    "route_data",
    [
        {},
        {"distance": 0, "duration": 0, "geometry": {
            "type": "LineString",
            "coordinates": [],
        }},
        {"distance": -1, "duration": 100, "geometry": {
            "type": "LineString",
            "coordinates": [[-96.8, 32.8], [-97.2, 33.2]],
        }},
        {"distance": 100, "duration": -1, "geometry": {
            "type": "LineString",
            "coordinates": [[-96.8, 32.8], [-97.2, 33.2]],
        }},
        {"distance": 100, "duration": 100, "geometry": {
            "type": "LineString",
            "coordinates": [],
        }},
    ],
)
@respx.mock
def test_unusable_route_is_rejected(
    route_data,
    route_settings,
    route_coordinates,
):
    respx.post(f"{BASE_URL}/route").mock(
        return_value=httpx.Response(
            200,
            json={
                "code": "Ok",
                "routes": [route_data],
            },
        )
    )

    with pytest.raises(RouteCalculationError):
        calculate_route(**route_coordinates)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("distance", float("nan")),
        ("distance", float("inf")),
        ("distance", float("-inf")),
        ("duration", float("nan")),
        ("duration", float("inf")),
        ("duration", float("-inf")),
    ],
)
@respx.mock
def test_non_finite_route_metrics_are_rejected(
    field,
    value,
    route_payload,
    route_settings,
    route_coordinates,
):
    route_payload["routes"][0][field] = value

    response_body = json.dumps(
        route_payload,
        allow_nan=True,
    )

    respx.post(f"{BASE_URL}/route").mock(
        return_value=httpx.Response(
            200,
            content=response_body,
            headers={"Content-Type": "application/json"},
        )
    )

    with pytest.raises(RouteCalculationError):
        calculate_route(**route_coordinates)


@pytest.mark.parametrize(
    "coordinates",
    [
        [],
        [[-96.8, 32.8]],
        [[-96.8, 32.8], ["invalid", 33.2]],
        [[-96.8, 32.8], [float("nan"), 33.2]],
        [[-96.8, 32.8], [float("inf"), 33.2]],
        [[-96.8, 32.8], [181, 33.2]],
        [[-96.8, 32.8], [-97.2, 91]],
    ],
)
@respx.mock
def test_invalid_route_geometry_is_rejected(
    coordinates,
    route_payload,
    route_settings,
    route_coordinates,
):
    route_payload["routes"][0]["geometry"]["coordinates"] = (
        coordinates
    )

    response_body = json.dumps(
        route_payload,
        allow_nan=True,
    )

    respx.post(f"{BASE_URL}/route").mock(
        return_value=httpx.Response(
            200,
            content=response_body,
            headers={"Content-Type": "application/json"},
        )
    )

    with pytest.raises(RouteCalculationError):
        calculate_route(**route_coordinates)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("origin_latitude", float("nan")),
        ("origin_latitude", float("inf")),
        ("origin_latitude", -91),
        ("origin_latitude", 91),
        ("origin_longitude", float("nan")),
        ("origin_longitude", float("inf")),
        ("origin_longitude", -181),
        ("origin_longitude", 181),
        ("destination_latitude", float("nan")),
        ("destination_latitude", float("inf")),
        ("destination_latitude", -91),
        ("destination_latitude", 91),
        ("destination_longitude", float("nan")),
        ("destination_longitude", float("inf")),
        ("destination_longitude", -181),
        ("destination_longitude", 181),
    ],
)
def test_invalid_coordinates_are_rejected(
    field,
    value,
    route_settings,
    route_coordinates,
):
    route_coordinates[field] = value

    with pytest.raises(RouteCalculationError):
        calculate_route(**route_coordinates)


@respx.mock
def test_invalid_json_response_raises_route_error(
    route_settings,
    route_coordinates,
):
    respx.post(f"{BASE_URL}/route").mock(
        return_value=httpx.Response(
            200,
            content=b"not valid json",
            headers={"Content-Type": "application/json"},
        )
    )

    with pytest.raises(RouteCalculationError):
        calculate_route(**route_coordinates)


@respx.mock
def test_empty_routes_response_raises_route_error(
    route_settings,
    route_coordinates,
):
    respx.post(f"{BASE_URL}/route").mock(
        return_value=httpx.Response(
            200,
            json={
                "code": "Ok",
                "routes": [],
            },
        )
    )

    with pytest.raises(RouteCalculationError):
        calculate_route(**route_coordinates)


@respx.mock
def test_provider_request_error_raises_route_error(
    route_settings,
    route_coordinates,
):
    respx.post(f"{BASE_URL}/route").mock(
        side_effect=httpx.ConnectError(
            "Connection failed"
        )
    )

    with pytest.raises(RouteCalculationError):
        calculate_route(**route_coordinates)
