from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from spotter_fuel_optimizer.services.fuel_station_loader import (
    FuelStation,
    FuelStationDataError,
    load_fuel_stations,
)
from spotter_fuel_optimizer.services.geocoding_service import (
    Coordinates,
    GeocodingError,
    geocode_station_address,
)


CHECKPOINT_INTERVAL = 50
GEOCODING_WORKERS = 8


def station_to_record(
    station: FuelStation,
    coordinates: Coordinates,
) -> dict:
    """Convert a fuel station and its coordinates to JSON data."""
    return {
        "station_id": station.station_id,
        "name": station.name,
        "address": station.address,
        "city": station.city,
        "state": station.state,
        "rack_id": station.rack_id,
        "price_per_gallon": str(station.price_per_gallon),
        "latitude": coordinates.latitude,
        "longitude": coordinates.longitude,
    }


def save_json_atomically(
    file_path: Path,
    data: list[dict],
) -> None:
    """Write JSON to a temporary file before replacing the destination."""
    temporary_path = file_path.with_suffix(
        file_path.suffix + ".tmp"
    )

    temporary_path.write_text(
        json.dumps(data, indent=2),
        encoding="utf-8",
    )

    temporary_path.replace(file_path)


def load_existing_records(file_path: Path) -> dict[str, dict]:
    """Load previously geocoded stations for resuming preprocessing."""
    if not file_path.exists():
        return {}

    try:
        records = json.loads(
            file_path.read_text(encoding="utf-8")
        )

    except (OSError, json.JSONDecodeError) as exc:
        raise CommandError(
            f"Could not read existing geocoded dataset: {file_path}. "
            "Fix or remove the invalid file before continuing."
        ) from exc

    if not isinstance(records, list):
        raise CommandError(
            "Existing geocoded dataset must contain a JSON list."
        )

    existing_records = {}

    for record in records:
        if not isinstance(record, dict):
            raise CommandError(
                "Existing geocoded dataset contains an invalid record."
            )

        station_id = record.get("station_id")

        if not isinstance(station_id, str) or not station_id:
            raise CommandError(
                "Existing geocoded dataset contains a record "
                "without a valid station ID."
            )

        try:
            latitude = float(record["latitude"])
            longitude = float(record["longitude"])

        except (KeyError, TypeError, ValueError) as exc:
            raise CommandError(
                f"Existing record for station {station_id} "
                "has invalid coordinates."
            ) from exc

        if (
            not -90 <= latitude <= 90
            or not -180 <= longitude <= 180
        ):
            raise CommandError(
                f"Existing record for station {station_id} "
                "has coordinates outside valid ranges."
            )

        existing_records[station_id] = record

    return existing_records


def refresh_existing_records(
    existing_records: dict[str, dict],
    stations: list[FuelStation],
) -> dict[str, dict]:
    """Keep valid coordinates but refresh station details from the CSV."""
    refreshed_records = {}

    for station in stations:
        existing = existing_records.get(station.station_id)

        if existing is None:
            continue

        refreshed_records[station.station_id] = {
            "station_id": station.station_id,
            "name": station.name,
            "address": station.address,
            "city": station.city,
            "state": station.state,
            "rack_id": station.rack_id,
            "price_per_gallon": str(station.price_per_gallon),
            "latitude": existing["latitude"],
            "longitude": existing["longitude"],
        }

    return refreshed_records


def geocode_station(
    station: FuelStation,
) -> tuple[FuelStation, Coordinates | None, str | None]:
    """Geocode one station and return a safe result for concurrent processing."""
    try:
        coordinates = geocode_station_address(
            station.address,
            station.city,
            station.state,
        )

        return station, coordinates, None

    except GeocodingError as exc:
        return station, None, str(exc)


class Command(BaseCommand):
    help = (
        "Geocode fuel stations using bounded concurrency and "
        "generate a resumable coordinate dataset."
    )

    def handle(self, *args, **options):
        try:
            stations = load_fuel_stations(
                settings.FUEL_STATIONS_FILE
            )

        except FuelStationDataError as exc:
            raise CommandError(str(exc)) from exc

        output_path = Path(
            settings.FUEL_STATIONS_COORDINATES_FILE
        )
        output_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        unresolved_path = output_path.with_name(
            "fuel_stations_unresolved.json"
        )

        existing_records = load_existing_records(output_path)

        existing_records = refresh_existing_records(
            existing_records,
            stations,
        )

        pending_stations = [
            station
            for station in stations
            if station.station_id not in existing_records
        ]

        total = len(stations)
        already_geocoded = len(existing_records)

        self.stdout.write(
            f"Loaded {already_geocoded} existing geocoded stations."
        )
        self.stdout.write(
            f"Stations remaining: {len(pending_stations)}."
        )
        self.stdout.write(
            f"Concurrent workers: {GEOCODING_WORKERS}."
        )

        unresolved = []
        newly_geocoded = 0
        failed = 0
        processed = 0

        try:
            with ThreadPoolExecutor(
                max_workers=GEOCODING_WORKERS
            ) as executor:
                for start in range(
                    0,
                    len(pending_stations),
                    CHECKPOINT_INTERVAL,
                ):
                    batch = pending_stations[
                        start:start + CHECKPOINT_INTERVAL
                    ]

                    results = executor.map(
                        geocode_station,
                        batch,
                    )

                    for station, coordinates, error in results:
                        processed += 1

                        if error:
                            failed += 1

                            unresolved.append(
                                {
                                    "station_id": station.station_id,
                                    "reason": error,
                                }
                            )

                            self.stderr.write(
                                f"Failed {station.station_id}: {error}"
                            )

                        else:
                            existing_records[station.station_id] = (
                                station_to_record(
                                    station,
                                    coordinates,
                                )
                            )

                            newly_geocoded += 1

                    save_json_atomically(
                        output_path,
                        list(existing_records.values()),
                    )

                    self.stdout.write(
                        f"Checkpoint saved: "
                        f"{len(existing_records)} stations geocoded. "
                        f"Processed {processed}/{len(pending_stations)} "
                        f"remaining stations."
                    )

        except KeyboardInterrupt:
            save_json_atomically(
                output_path,
                list(existing_records.values()),
            )

            self.stdout.write(
                self.style.WARNING(
                    "\nPreprocessing interrupted. "
                    f"Saved {len(existing_records)} geocoded stations. "
                    "Run the command again to resume."
                )
            )
            return

        try:
            save_json_atomically(
                output_path,
                list(existing_records.values()),
            )

            save_json_atomically(
                unresolved_path,
                unresolved,
            )

        except OSError as exc:
            raise CommandError(
                f"Could not save preprocessing results: {exc}"
            ) from exc

        self.stdout.write(
            self.style.SUCCESS(
                f"Saved {len(existing_records)} geocoded stations "
                f"to {output_path}."
            )
        )

        self.stdout.write(
            f"Newly geocoded: {newly_geocoded}"
        )

        self.stdout.write(
            f"Previously geocoded and reused: {already_geocoded}"
        )

        self.stdout.write(
            self.style.WARNING(
                f"Unresolved stations this run: {failed}. "
                f"See {unresolved_path}"
            )
        )
