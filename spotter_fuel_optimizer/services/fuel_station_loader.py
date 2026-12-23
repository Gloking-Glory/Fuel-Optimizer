import csv
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path


@dataclass(frozen=True, slots=True)
class FuelStation:
    station_id: str
    name: str
    address: str
    city: str
    state: str
    rack_id: str
    price_per_gallon: Decimal


REQUIRED_COLUMNS = {
    "OPIS Truckstop ID",
    "Truckstop Name",
    "Address",
    "City",
    "State",
    "Rack ID",
    "Retail Price",
}


class FuelStationDataError(Exception):
    """Raised when the fuel station dataset cannot be loaded."""


def load_fuel_stations(file_path: str | Path) -> list[FuelStation]:
    path = Path(file_path)

    if not path.is_file():
        raise FuelStationDataError(
            f"Fuel station dataset not found: {path}"
        )

    stations: dict[str, FuelStation] = {}

    try:
        with path.open("r", encoding="utf-8-sig", newline="") as csv_file:
            reader = csv.DictReader(csv_file)

            if not reader.fieldnames:
                raise FuelStationDataError(
                    "Fuel station CSV is empty or missing headers."
                )

            missing_columns = REQUIRED_COLUMNS - set(reader.fieldnames)

            if missing_columns:
                raise FuelStationDataError(
                    "Fuel station CSV is missing required columns: "
                    + ", ".join(sorted(missing_columns))
                )

            for row in reader:
                station_id = (row.get("OPIS Truckstop ID") or "").strip()

                if not station_id:
                    continue

                name = (row.get("Truckstop Name") or "").strip()
                address = (row.get("Address") or "").strip()
                city = (row.get("City") or "").strip()
                state = (row.get("State") or "").strip()
                rack_id = (row.get("Rack ID") or "").strip()

                # Skip records without usable station location details.
                if not all((name, address, city, state)):
                    continue

                try:
                    price = Decimal(
                        (row.get("Retail Price") or "").strip()
                    )
                except InvalidOperation:
                    continue

                if not price.is_finite() or price <= 0:
                    continue

                station = FuelStation(
                    station_id=station_id,
                    name=name,
                    address=address,
                    city=city,
                    state=state,
                    rack_id=rack_id,
                    price_per_gallon=price,
                )

                existing = stations.get(station_id)

                if (
                    existing is None
                    or station.price_per_gallon
                    < existing.price_per_gallon
                ):
                    stations[station_id] = station

    except UnicodeDecodeError as exc:
        raise FuelStationDataError(
            "Fuel station CSV could not be decoded as UTF-8."
        ) from exc

    return list(stations.values())
