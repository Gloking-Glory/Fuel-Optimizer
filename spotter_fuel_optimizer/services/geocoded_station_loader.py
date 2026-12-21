import json
from dataclasses import dataclass
from decimal import Decimal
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
        records = json.loads(
            path.read_text(encoding="utf-8")
        )

    except (OSError, json.JSONDecodeError) as exc:
        raise FuelStationDataError(
            "Could not read geocoded station dataset."
        ) from exc

    if not isinstance(records, list):
        raise FuelStationDataError(
            "Geocoded station dataset must contain a list."
        )

    stations = []

    for record in records:
        try:
            station = FuelStation(
                station_id=str(record["station_id"]),
                name=str(record["name"]),
                address=str(record["address"]),
                city=str(record["city"]),
                state=str(record["state"]),
                rack_id=str(record["rack_id"]),
                price_per_gallon=Decimal(
                    str(record["price_per_gallon"])
                ),
            )

            coordinates = Coordinates(
                latitude=float(record["latitude"]),
                longitude=float(record["longitude"]),
            )

        except (KeyError, TypeError, ValueError) as exc:
            raise FuelStationDataError(
                "Geocoded dataset contains an invalid record."
            ) from exc

        if (
            not coordinates.latitude >= -90
            or not coordinates.latitude <= 90
            or not coordinates.longitude >= -180
            or not coordinates.longitude <= 180
        ):
            raise FuelStationDataError(
                f"Invalid coordinates for station {station.station_id}."
            )

        stations.append(
            GeocodedFuelStation(
                station=station,
                coordinates=coordinates,
            )
        )

    return stations
