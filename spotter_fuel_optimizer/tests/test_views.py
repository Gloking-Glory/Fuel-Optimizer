import json
from unittest.mock import patch

import pytest
from django.test import override_settings
from rest_framework.test import APIClient

from spotter_fuel_optimizer.services.fuel_station_loader import (
    FuelStationDataError,
)


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def valid_dataset(tmp_path):
    record = {
        "station_id": "1001",
        "name": "Test Truckstop",
        "address": "100 Highway Road",
        "city": "Dallas",
        "state": "TX",
        "rack_id": "1",
        "price_per_gallon": "3.50",
        "latitude": 32.7767,
        "longitude": -96.7970,
    }

    path = tmp_path / "stations.json"
    path.write_text(json.dumps([record]), encoding="utf-8")

    return path


def test_health_check_returns_healthy_when_dataset_is_valid(
    api_client,
    valid_dataset,
):
    with override_settings(
        FUEL_STATIONS_COORDINATES_FILE=valid_dataset,
        SECURE_SSL_REDIRECT=False,
    ):
        response = api_client.get("/api/v1/health_check/")

    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "service": "spotter-fuel-optimizer",
        "checks": {
            "station_dataset": "available",
        },
        "station_count": 1,
    }


def test_health_check_returns_503_when_dataset_is_missing(
    api_client,
    tmp_path,
):
    missing_path = tmp_path / "missing.json"

    with override_settings(
        FUEL_STATIONS_COORDINATES_FILE=missing_path,
        SECURE_SSL_REDIRECT=False,
    ):
        response = api_client.get("/api/v1/health_check/")

    assert response.status_code == 503
    assert response.json()["status"] == "unhealthy"
    assert response.json()["checks"]["station_dataset"] == "failed"


def test_health_check_returns_503_when_dataset_is_invalid(
    api_client,
    tmp_path,
):
    invalid_path = tmp_path / "invalid.json"
    invalid_path.write_text("{bad json", encoding="utf-8")

    with override_settings(
        FUEL_STATIONS_COORDINATES_FILE=invalid_path,
        SECURE_SSL_REDIRECT=False,
    ):
        response = api_client.get("/api/v1/health_check/")

    assert response.status_code == 503
    assert response.json()["status"] == "unhealthy"
    assert response.json()["checks"]["station_dataset"] == "failed"


def test_optimization_returns_503_when_station_dataset_is_invalid(
    api_client,
    tmp_path,
):
    payload = {
        "origin": "Dallas, TX",
        "destination": "Houston, TX",
    }

    with (
        override_settings(
            FUEL_STATIONS_COORDINATES_FILE=(
                tmp_path / "missing-stations.json"
            ),
            SECURE_SSL_REDIRECT=False,
        ),
        patch("spotter_fuel_optimizer.views.geocode_location"),
        patch("spotter_fuel_optimizer.views.calculate_route"),
        patch(
            "spotter_fuel_optimizer.views.load_geocoded_fuel_stations",
            side_effect=FuelStationDataError(
                "Geocoded station dataset not found."
            ),
        ),
    ):
        response = api_client.post(
            "/api/v1/fuel-optimization/",
            payload,
            format="json",
        )

    assert response.status_code == 503
    assert "station" in response.json()["error"].lower()
