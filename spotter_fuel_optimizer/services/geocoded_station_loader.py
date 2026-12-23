import json
import math
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

from spotter_fuel_optimizer.services.fuel_station_loader import (
    FuelStation,
    FuelStationDataError,
)
from spotter_fuel_optimizer.services.geocoding_service import (
    Coordinates,
)


@dataclass(frozen=True, slots=True)
class GeocodedFuelStation:
    station: FuelStation
    coordinates: Coordinates


def load_geocoded_fuel_stations(
    file_path: str | Path,
) -> list[GeocodedFuelStation]:
    path = Path(file_path)

    if not path.is_file():
        raise FuelStationDataError(
            f"Geocoded dataset not found: {path}"
        )

    try:
        records = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FuelStationDataError(
            "Could not read geocoded station dataset."
        ) from exc

    if not isinstance(records, list) or not records:
        raise FuelStationDataError(
            "Geocoded station dataset must contain a non-empty list."
        )

    stations = []
    station_ids = set()

    for index, record in enumerate(records):
        if not isinstance(record, dict):
            raise FuelStationDataError(
                f"Invalid geocoded station record at index {index}."
            )

        try:
            station_id = str(record["station_id"]).strip()
            name = str(record["name"]).strip()
            address = str(record["address"]).strip()
            city = str(record["city"]).strip()
            state = str(record["state"]).strip()
            rack_id = str(record["rack_id"]).strip()

            price = Decimal(str(record["price_per_gallon"]))
            latitude = float(record["latitude"])
            longitude = float(record["longitude"])

        except (KeyError, TypeError, ValueError, InvalidOperation) as exc:
            raise FuelStationDataError(
                f"Invalid geocoded station record at index {index}."
            ) from exc

        if not all((station_id, name, address, city, state)):
            raise FuelStationDataError(
                f"Missing required station data at index {index}."
            )

        if station_id in station_ids:
            raise FuelStationDataError(
                f"Duplicate station ID: {station_id}."
            )

        if not price.is_finite() or price <= 0:
            raise FuelStationDataError(
                f"Invalid fuel price for station {station_id}."
            )

        if (
            not math.isfinite(latitude)
            or not math.isfinite(longitude)
            or not -90 <= latitude <= 90
            or not -180 <= longitude <= 180
        ):
            raise FuelStationDataError(
                f"Invalid coordinates for station {station_id}."
            )

        station_ids.add(station_id)

        stations.append(
            GeocodedFuelStation(
                station=FuelStation(
                    station_id=station_id,
                    name=name,
                    address=address,
                    city=city,
                    state=state,
                    rack_id=rack_id,
                    price_per_gallon=price,
                ),
                coordinates=Coordinates(
                    latitude=latitude,
                    longitude=longitude,
                ),
            )
        )

    return stations
