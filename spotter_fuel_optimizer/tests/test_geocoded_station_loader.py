import json
from decimal import Decimal

import pytest

from spotter_fuel_optimizer.services.fuel_station_loader import (
    FuelStationDataError,
)
from spotter_fuel_optimizer.services.geocoded_station_loader import (
    load_geocoded_fuel_stations,
)


@pytest.fixture
def valid_record():
    return {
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


@pytest.fixture
def dataset_file(tmp_path, valid_record):
    path = tmp_path / "stations.json"
    path.write_text(
        json.dumps([valid_record]),
        encoding="utf-8",
    )
    return path


def test_loads_valid_dataset(dataset_file):
    stations = load_geocoded_fuel_stations(dataset_file)

    assert len(stations) == 1

    station = stations[0]

    assert station.station.station_id == "1001"
    assert station.station.name == "Test Truckstop"
    assert station.station.price_per_gallon == Decimal("3.50")
    assert station.coordinates.latitude == pytest.approx(32.7767)
    assert station.coordinates.longitude == pytest.approx(-96.7970)


def test_missing_dataset_raises_error(tmp_path):
    path = tmp_path / "missing.json"

    with pytest.raises(
        FuelStationDataError,
        match="Geocoded dataset not found",
    ):
        load_geocoded_fuel_stations(path)


def test_malformed_json_raises_error(tmp_path):
    path = tmp_path / "stations.json"
    path.write_text("{invalid json", encoding="utf-8")

    with pytest.raises(
        FuelStationDataError,
        match="Could not read geocoded station dataset",
    ):
        load_geocoded_fuel_stations(path)


@pytest.mark.parametrize(
    "content",
    [
        "{}",
        "null",
        '"stations"',
        "[]",
    ],
)
def test_invalid_dataset_root_raises_error(tmp_path, content):
    path = tmp_path / "stations.json"
    path.write_text(content, encoding="utf-8")

    with pytest.raises(FuelStationDataError):
        load_geocoded_fuel_stations(path)


def test_non_object_record_raises_error(
    tmp_path,
    valid_record,
):
    path = tmp_path / "stations.json"
    path.write_text(
        json.dumps([valid_record, "invalid record"]),
        encoding="utf-8",
    )

    with pytest.raises(
        FuelStationDataError,
        match="Invalid geocoded station record",
    ):
        load_geocoded_fuel_stations(path)


@pytest.mark.parametrize(
    "field",
    [
        "station_id",
        "name",
        "address",
        "city",
        "state",
        "rack_id",
        "price_per_gallon",
        "latitude",
        "longitude",
    ],
)
def test_missing_field_raises_error(
    tmp_path,
    valid_record,
    field,
):
    record = valid_record.copy()
    del record[field]

    path = tmp_path / "stations.json"
    path.write_text(json.dumps([record]), encoding="utf-8")

    with pytest.raises(FuelStationDataError):
        load_geocoded_fuel_stations(path)


@pytest.mark.parametrize(
    "field",
    ["station_id", "name", "address", "city", "state"],
)
def test_blank_required_field_raises_error(
    tmp_path,
    valid_record,
    field,
):
    record = valid_record.copy()
    record[field] = "   "

    path = tmp_path / "stations.json"
    path.write_text(json.dumps([record]), encoding="utf-8")

    with pytest.raises(
        FuelStationDataError,
        match="Missing required station data",
    ):
        load_geocoded_fuel_stations(path)


def test_duplicate_station_id_raises_error(
    tmp_path,
    valid_record,
):
    path = tmp_path / "stations.json"
    path.write_text(
        json.dumps([valid_record, valid_record]),
        encoding="utf-8",
    )

    with pytest.raises(
        FuelStationDataError,
        match="Duplicate station ID",
    ):
        load_geocoded_fuel_stations(path)


@pytest.mark.parametrize(
    "price",
    [
        "0",
        "-1",
        "NaN",
        "Infinity",
        "-Infinity",
        "invalid",
    ],
)
def test_invalid_price_raises_error(
    tmp_path,
    valid_record,
    price,
):
    record = valid_record.copy()
    record["price_per_gallon"] = price

    path = tmp_path / "stations.json"
    path.write_text(json.dumps([record]), encoding="utf-8")

    with pytest.raises(FuelStationDataError):
        load_geocoded_fuel_stations(path)


@pytest.mark.parametrize(
    ("latitude", "longitude"),
    [
        (91, 0),
        (-91, 0),
        (0, 181),
        (0, -181),
        ("NaN", 0),
        ("Infinity", 0),
        (0, "Infinity"),
    ],
)
def test_invalid_coordinates_raise_error(
    tmp_path,
    valid_record,
    latitude,
    longitude,
):
    record = valid_record.copy()
    record["latitude"] = latitude
    record["longitude"] = longitude

    path = tmp_path / "stations.json"
    path.write_text(json.dumps([record]), encoding="utf-8")

    with pytest.raises(FuelStationDataError):
        load_geocoded_fuel_stations(path)
