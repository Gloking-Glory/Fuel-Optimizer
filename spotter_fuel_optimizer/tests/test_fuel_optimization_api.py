from decimal import Decimal
from unittest.mock import patch

import pytest
from django.test import override_settings
from rest_framework.test import APIClient

from spotter_fuel_optimizer.services.geocoding_service import (
    Coordinates,
    GeocodingError,
    GeocodingProviderError,
)

from spotter_fuel_optimizer.services.route_service import (
    Route,
    RouteCalculationError,
)
from spotter_fuel_optimizer.services.fuel_station_route_matcher import (
    RouteStationMatch,
    RouteStationMatchResult,
)
from spotter_fuel_optimizer.services.fuel_station_loader import (
    FuelStation,
    FuelStationDataError,
)
from spotter_fuel_optimizer.services.fuel_optimizer import (
    FuelOptimizationError,
    FuelOptimizationResult,
    FuelStop,
)


@pytest.fixture
def mock_route():
    return Route(
        distance_miles=300,
        duration_seconds=18000,
        geometry=[
            [-97.7431, 30.2672],
            [-98.0, 31.0],
        ],
    )


@pytest.fixture
def api_client():
    with override_settings(SECURE_SSL_REDIRECT=False):
        yield APIClient()


@pytest.fixture
def mock_station():
    station = FuelStation(
        station_id="123",
        name="Test Truck Stop",
        address="123 Main Street",
        city="Austin",
        state="TX",
        rack_id="123",
        price_per_gallon=Decimal("3.50"),
    )

    return RouteStationMatch(
        station=station,
        coordinates=Coordinates(30.2672, -97.7431),
        distance_to_route_miles=1,
        route_position_miles=100,
    )


@patch(
    "spotter_fuel_optimizer.views.optimize_fuel_stops"
)
@patch(
    "spotter_fuel_optimizer.views.match_stations_to_route"
)
@patch(
    "spotter_fuel_optimizer.views.load_geocoded_fuel_stations"
)
@patch(
    "spotter_fuel_optimizer.views.calculate_route"
)
@patch(
    "spotter_fuel_optimizer.views.geocode_location"
)
def test_fuel_optimization_api_returns_plan(
    mock_geocode,
    mock_calculate_route,
    mock_load_stations,
    mock_match_stations,
    mock_optimize,
    api_client,
    mock_route,
    mock_station,
):
    mock_geocode.side_effect = [
        Coordinates(32.7767, -96.7970),
        Coordinates(34.0522, -118.2437),
    ]

    mock_calculate_route.return_value = mock_route
    mock_load_stations.return_value = []
    mock_match_stations.return_value = RouteStationMatchResult(
        matches=(mock_station,)
    )

    mock_optimize.return_value = FuelOptimizationResult(
        stops=(
            FuelStop(
                station=mock_station,
                gallons_to_purchase=Decimal("10"),
                fuel_after_purchase_gallons=Decimal("20"),
                fuel_cost=Decimal("35.00"),
            ),
        ),
        total_fuel_cost=Decimal("35.00"),
        starting_fuel_gallons=Decimal("25"),
        ending_fuel_gallons=Decimal("5"),
        total_distance_miles=300,
    )

    response = api_client.post(
        "/api/v1/fuel-optimization/",
        {
            "origin": "Dallas, TX",
            "destination": "Los Angeles, CA",
        },
        format="json",
    )

    assert response.status_code == 200
    assert response.data["route"]["distance_miles"] == 300
    assert response.data["fuel"]["total_cost"] == "35.00"
    assert len(response.data["stops"]) == 1


def test_fuel_optimization_api_rejects_missing_locations(
    api_client,
):
    response = api_client.post(
        "/api/v1/fuel-optimization/",
        {"origin": "Dallas, TX"},
        format="json",
    )

    assert response.status_code == 400


@patch(
    "spotter_fuel_optimizer.views.geocode_location",
    side_effect=GeocodingError("Location could not be resolved."),
)
def test_fuel_optimization_api_returns_geocoding_error(
    mock_geocode,
    api_client,
):
    response = api_client.post(
        "/api/v1/fuel-optimization/",
        {
            "origin": "Unknown Place",
            "destination": "Los Angeles, CA",
        },
        format="json",
    )

    assert response.status_code == 400
    assert response.data["error"] == "Location could not be resolved."


@patch(
    "spotter_fuel_optimizer.views.geocode_location",
    side_effect=GeocodingProviderError(
        "Geocoding provider request timed out."
    ),
)
def test_fuel_optimization_api_returns_gateway_error_on_geocoding_provider_failure(
    mock_geocode,
    api_client,
):
    response = api_client.post(
        "/api/v1/fuel-optimization/",
        {
            "origin": "Dallas, TX",
            "destination": "Los Angeles, CA",
        },
        format="json",
    )

    assert response.status_code == 502
    assert response.data["error"] == (
        "Geocoding provider request timed out."
    )


@patch(
    "spotter_fuel_optimizer.views.calculate_route",
    side_effect=RouteCalculationError(
        "Routing provider request failed."
    ),
)
@patch(
    "spotter_fuel_optimizer.views.geocode_location",
    return_value=Coordinates(32.7767, -96.7970),
)
def test_fuel_optimization_api_returns_gateway_error_on_route_failure(
    mock_geocode,
    mock_calculate_route,
    api_client,
):
    response = api_client.post(
        "/api/v1/fuel-optimization/",
        {
            "origin": "Dallas, TX",
            "destination": "Los Angeles, CA",
        },
        format="json",
    )

    assert response.status_code == 502
    assert response.data["error"] == (
        "Routing provider request failed."
    )


@patch(
    "spotter_fuel_optimizer.views.load_geocoded_fuel_stations",
    side_effect=FuelStationDataError(
        "Fuel station dataset could not be loaded."
    ),
)
@patch(
    "spotter_fuel_optimizer.views.calculate_route",
)
@patch(
    "spotter_fuel_optimizer.views.geocode_location",
    return_value=Coordinates(32.7767, -96.7970),
)
def test_fuel_optimization_api_returns_service_unavailable_on_station_data_error(
    mock_geocode,
    mock_calculate_route,
    mock_load_stations,
    api_client,
    mock_route,
):
    mock_calculate_route.return_value = mock_route

    response = api_client.post(
        "/api/v1/fuel-optimization/",
        {
            "origin": "Dallas, TX",
            "destination": "Los Angeles, CA",
        },
        format="json",
    )

    assert response.status_code == 503
    assert response.data["error"] == (
        "Fuel station dataset is unavailable or invalid."
    )


@patch(
    "spotter_fuel_optimizer.views.optimize_fuel_stops",
    side_effect=FuelOptimizationError(
        "No feasible fuel stop plan exists."
    ),
)
@patch(
    "spotter_fuel_optimizer.views.match_stations_to_route",
)
@patch(
    "spotter_fuel_optimizer.views.load_geocoded_fuel_stations",
    return_value=[],
)
@patch(
    "spotter_fuel_optimizer.views.calculate_route",
)
@patch(
    "spotter_fuel_optimizer.views.geocode_location",
    return_value=Coordinates(32.7767, -96.7970),
)
def test_fuel_optimization_api_returns_unprocessable_entity_on_optimization_error(
    mock_geocode,
    mock_calculate_route,
    mock_load_stations,
    mock_match_stations,
    mock_optimize,
    api_client,
    mock_route,
):
    mock_calculate_route.return_value = mock_route

    response = api_client.post(
        "/api/v1/fuel-optimization/",
        {
            "origin": "Dallas, TX",
            "destination": "Los Angeles, CA",
        },
        format="json",
    )

    assert response.status_code == 422
    assert response.data["error"] == (
        "No feasible fuel stop plan exists."
    )
