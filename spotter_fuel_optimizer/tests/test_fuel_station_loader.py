import csv
from decimal import Decimal

import pytest

from spotter_fuel_optimizer.services.fuel_station_loader import (
    FuelStationDataError,
    load_fuel_stations,
)


HEADERS = [
    "OPIS Truckstop ID",
    "Truckstop Name",
    "Address",
    "City",
    "State",
    "Rack ID",
    "Retail Price",
]


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=HEADERS)
        writer.writeheader()
        writer.writerows(rows)


def station_row(station_id="100", price="3.50", **overrides):
    row = {
        "OPIS Truckstop ID": station_id,
        "Truckstop Name": "Example Truckstop",
        "Address": "100 Highway Road",
        "City": "Dallas",
        "State": "TX",
        "Rack ID": "1",
        "Retail Price": price,
    }
    row.update(overrides)
    return row


def test_loads_and_normalizes_station_records(tmp_path):
    csv_path = tmp_path / "stations.csv"
    write_csv(csv_path, [station_row()])

    stations = load_fuel_stations(csv_path)

    assert len(stations) == 1
    assert stations[0].station_id == "100"
    assert stations[0].name == "Example Truckstop"
    assert stations[0].price_per_gallon == Decimal("3.50")


def test_duplicate_station_id_keeps_lowest_valid_price(tmp_path):
    csv_path = tmp_path / "stations.csv"
    write_csv(
        csv_path,
        [
            station_row(price="3.80"),
            station_row(price="3.25"),
        ],
    )

    stations = load_fuel_stations(csv_path)

    assert len(stations) == 1
    assert stations[0].price_per_gallon == Decimal("3.25")


@pytest.mark.parametrize("price", ["", "invalid", "0", "-1"])
def test_skips_invalid_prices(tmp_path, price):
    csv_path = tmp_path / "stations.csv"
    write_csv(csv_path, [station_row(price=price)])

    assert load_fuel_stations(csv_path) == []


def test_missing_file_raises_clear_error(tmp_path):
    with pytest.raises(FuelStationDataError, match="not found"):
        load_fuel_stations(tmp_path / "missing.csv")


def test_missing_required_column_raises_error(tmp_path):
    csv_path = tmp_path / "stations.csv"

    with csv_path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["OPIS Truckstop ID", "Retail Price"])

    with pytest.raises(FuelStationDataError, match="missing required columns"):
        load_fuel_stations(csv_path)


def test_load_fuel_stations_keeps_cheapest_price_and_station_details(
    tmp_path,
):
    csv_file = tmp_path / "fuel_stations.csv"
    csv_file.write_text(
        "OPIS Truckstop ID,Truckstop Name,Address,City,State,Rack ID,Retail Price\n"
        "123,Travel Center A,I-80 Exit 10,Lincoln,NE,100,3.85\n"
        "123,Travel Center A,I-80 Exit 10,Lincoln,NE,100,3.65\n"
        "123,Travel Center A,I-80 Exit 10,Lincoln,NE,100,3.95\n",
        encoding="utf-8",
    )

    stations = load_fuel_stations(csv_file)

    assert len(stations) == 1

    station = stations[0]

    assert station.station_id == "123"
    assert station.name == "Travel Center A"
    assert station.address == "I-80 Exit 10"
    assert station.city == "Lincoln"
    assert station.state == "NE"
    assert station.rack_id == "100"
    assert station.price_per_gallon == Decimal("3.65")