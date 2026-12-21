import json
from decimal import Decimal

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from spotter_fuel_optimizer.services.fuel_station_loader import FuelStation
from spotter_fuel_optimizer.services.geocoding_service import (
    Coordinates,
    GeocodingError,
)


@pytest.fixture
def source_stations():
    return [
        FuelStation(
            station_id="1001",
            name="Station A",
            address="100 Main St",
            city="Dallas",
            state="TX",
            rack_id="1",
            price_per_gallon=Decimal("3.50"),
        ),
        FuelStation(
            station_id="1002",
            name="Station B",
            address="200 Main St",
            city="Dallas",
            state="TX",
            rack_id="2",
            price_per_gallon=Decimal("3.60"),
        ),
        FuelStation(
            station_id="1003",
            name="Station C",
            address="300 Main St",
            city="Dallas",
            state="TX",
            rack_id="3",
            price_per_gallon=Decimal("3.70"),
        ),
    ]


@pytest.fixture
def configured_paths(tmp_path, settings):
    settings.FUEL_STATIONS_FILE = str(
        tmp_path / "fuel_stations.csv"
    )

    output_path = tmp_path / "fuel_stations_geocoded.json"
    settings.FUEL_STATIONS_COORDINATES_FILE = str(output_path)

    return output_path


def geocode_success(address, city, state):
    coordinates_by_address = {
        "100 Main St": Coordinates(32.7767, -96.7970),
        "200 Main St": Coordinates(32.7800, -96.7900),
        "300 Main St": Coordinates(32.7850, -96.7850),
    }

    return coordinates_by_address[address]


def patch_station_loader(monkeypatch, stations):
    monkeypatch.setattr(
        "spotter_fuel_optimizer.management.commands."
        "preprocess_fuel_stations.load_fuel_stations",
        lambda _: stations,
    )


def patch_geocoder(monkeypatch, geocoder):
    monkeypatch.setattr(
        "spotter_fuel_optimizer.management.commands."
        "preprocess_fuel_stations.geocode_station_address",
        geocoder,
    )


def read_records(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_preprocessing_creates_coordinate_dataset(
    monkeypatch,
    configured_paths,
    source_stations,
):
    patch_station_loader(monkeypatch, source_stations)
    patch_geocoder(monkeypatch, geocode_success)

    call_command("preprocess_fuel_stations")

    records = read_records(configured_paths)

    assert len(records) == 3
    assert {record["station_id"] for record in records} == {
        "1001",
        "1002",
        "1003",
    }

    assert records[0]["latitude"] == 32.7767
    assert records[0]["longitude"] == -96.7970
    assert records[0]["price_per_gallon"] == "3.50"


def test_existing_records_are_skipped_on_resume(
    monkeypatch,
    configured_paths,
    source_stations,
):
    configured_paths.write_text(
        json.dumps(
            [
                {
                    "station_id": "1001",
                    "name": "Station A",
                    "address": "100 Main St",
                    "city": "Dallas",
                    "state": "TX",
                    "rack_id": "1",
                    "price_per_gallon": "3.50",
                    "latitude": 32.7767,
                    "longitude": -96.7970,
                }
            ]
        ),
        encoding="utf-8",
    )

    patch_station_loader(monkeypatch, source_stations)

    geocoded_addresses = []

    def geocode(address, city, state):
        geocoded_addresses.append(address)
        return geocode_success(address, city, state)

    patch_geocoder(monkeypatch, geocode)

    call_command("preprocess_fuel_stations")

    assert geocoded_addresses == [
        "200 Main St",
        "300 Main St",
    ]
    assert len(read_records(configured_paths)) == 3


def test_failed_station_is_reported_and_retried_next_run(
    monkeypatch,
    configured_paths,
    source_stations,
):
    patch_station_loader(monkeypatch, source_stations)

    failed_once = True

    def geocode(address, city, state):
        nonlocal failed_once

        if address == "200 Main St" and failed_once:
            failed_once = False
            raise GeocodingError("Temporary provider failure")

        return geocode_success(address, city, state)

    patch_geocoder(monkeypatch, geocode)

    call_command("preprocess_fuel_stations")

    records = read_records(configured_paths)

    assert {record["station_id"] for record in records} == {
        "1001",
        "1003",
    }

    unresolved_path = configured_paths.with_name(
        "fuel_stations_unresolved.json"
    )

    unresolved = read_records(unresolved_path)

    assert unresolved == [
        {
            "station_id": "1002",
            "reason": "Temporary provider failure",
        }
    ]

    call_command("preprocess_fuel_stations")

    records = read_records(configured_paths)

    assert {record["station_id"] for record in records} == {
        "1001",
        "1002",
        "1003",
    }


def test_interruption_preserves_geocoded_progress(
    monkeypatch,
    configured_paths,
    source_stations,
):
    patch_station_loader(monkeypatch, source_stations)

    geocoded_count = 0

    def geocode(address, city, state):
        nonlocal geocoded_count
        geocoded_count += 1

        if geocoded_count == 3:
            raise KeyboardInterrupt

        return geocode_success(address, city, state)

    patch_geocoder(monkeypatch, geocode)

    call_command("preprocess_fuel_stations")

    records = read_records(configured_paths)

    assert {record["station_id"] for record in records} == {
        "1001",
        "1002",
    }


def test_invalid_existing_json_stops_without_overwriting(
    monkeypatch,
    configured_paths,
    source_stations,
):
    configured_paths.write_text(
        "{invalid json",
        encoding="utf-8",
    )

    patch_station_loader(monkeypatch, source_stations)

    with pytest.raises(CommandError):
        call_command("preprocess_fuel_stations")

    assert configured_paths.read_text(
        encoding="utf-8"
    ) == "{invalid json"


def test_stale_existing_records_are_removed(
    monkeypatch,
    configured_paths,
    source_stations,
):
    configured_paths.write_text(
        json.dumps(
            [
                {
                    "station_id": "OLD-STATION",
                    "name": "Old Station",
                    "address": "Old Address",
                    "city": "Dallas",
                    "state": "TX",
                    "rack_id": "99",
                    "price_per_gallon": "3.50",
                    "latitude": 32.7767,
                    "longitude": -96.7970,
                }
            ]
        ),
        encoding="utf-8",
    )

    patch_station_loader(monkeypatch, source_stations)
    patch_geocoder(monkeypatch, geocode_success)

    call_command("preprocess_fuel_stations")

    records = read_records(configured_paths)

    assert len(records) == 3
    assert "OLD-STATION" not in {
        record["station_id"] for record in records
    }
