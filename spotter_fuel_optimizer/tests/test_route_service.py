import httpx
import pytest
from django.test import override_settings

import json

import respx

from spotter_fuel_optimizer.services.route_service import (
    RouteCalculationError   ,
    calculate_route,
)


BASE_URL = "https://routing.example.com"


@pytest.fixture
def route_payload():
    return {
        "trip": {
            "summary": {
                "length": 120.5,
                "time": 7200,
            },
            "legs": [
                {
                    "shape": {
                        "type": "LineString",
                        "coordinates": [
                            [-96.8, 32.8],
                            [-97.0, 33.0],
                            [-97.2, 33.2],
                        ],
                    },
                },
            ],
        },
    }


@pytest.fixture
def route_settings():
    with override_settings(
        ROUTING_API_BASE_URL=BASE_URL,
        ROUTING_API_TIMEOUT_SECONDS=5,
    ):
        yield


@respx.mock
def test_calculates_route_successfully(route_payload, route_settings):
    route_response = respx.post(
        f"{BASE_URL}/route"
    ).mock(
        return_value=httpx.Response(
            200,
            json=route_payload,
        )
    )

    route = calculate_route(
        origin_latitude=32.8,
        origin_longitude=-96.8,
        destination_latitude=33.2,
        destination_longitude=-97.2,
    )

    assert route.distance_miles == 120.5
    assert route.duration_seconds == 7200
    assert route.geometry == [
        [-96.8, 32.8],
        [-97.0, 33.0],
        [-97.2, 33.2],
    ]

    assert route_response.called
    assert route_response.calls[0].request.content


@respx.mock
def test_provider_timeout_raises_route_error(route_settings):
    respx.post(f"{BASE_URL}/route").mock(
        side_effect=httpx.TimeoutException(
            "Request timed out"
        )
    )

    with pytest.raises(
        RouteCalculationError,
        match="timed out",
    ):
        calculate_route(
            32.8,
            -96.8,
            33.2,
            -97.2,
        )


@respx.mock
def test_provider_http_error_raises_route_error(route_settings):
    respx.post(f"{BASE_URL}/route").mock(
        return_value=httpx.Response(503)
    )

    with pytest.raises(
        RouteCalculationError,
        match="unsuccessful response",
    ):
        calculate_route(
            32.8,
            -96.8,
            33.2,
            -97.2,
        )


@respx.mock
def test_invalid_provider_response_raises_route_error(route_settings):
    respx.post(f"{BASE_URL}/route").mock(
        return_value=httpx.Response(
            200,
            json={"unexpected": "data"},
        )
    )

    with pytest.raises(
        RouteCalculationError,
        match="invalid route structure",
    ):
        calculate_route(
            32.8,
            -96.8,
            33.2,
            -97.2,
        )


@respx.mock
def test_unusable_route_is_rejected(route_settings):
    respx.post(f"{BASE_URL}/route").mock(
        return_value=httpx.Response(
            200,
            json={
                "trip": {
                    "summary": {
                        "length": 0,
                        "time": 0,
                    },
                    "legs": [
                        {
                            "shape": {
                                "type": "LineString",
                                "coordinates": [],
                            },
                        },
                    ],
                },
            },
        )
    )

    with pytest.raises(
        RouteCalculationError,
        match="unusable route",
    ):
        calculate_route(
            32.8,
            -96.8,
            33.2,
            -97.2,
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("length", float("nan")),
        ("length", float("inf")),
        ("length", float("-inf")),
        ("time", float("nan")),
        ("time", float("inf")),
        ("time", float("-inf")),
    ],
)
@respx.mock
def test_non_finite_route_metrics_are_rejected(
    field,
    value,
    route_payload,
    route_settings,
):
    route_payload["trip"]["summary"][field] = value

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

    with pytest.raises(
        RouteCalculationError,
        match="unusable route",
    ):
        calculate_route(
            32.8,
            -96.8,
            33.2,
            -97.2,
        )
