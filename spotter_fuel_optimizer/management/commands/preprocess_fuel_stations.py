import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from spotter_fuel_optimizer.services.fuel_station_loader import (
    load_fuel_stations,
)
from spotter_fuel_optimizer.services.geocoding_service import (
    GeocodingError,
    geocode_station_address,
)


class Command(BaseCommand):
    help = "Geocode fuel stations and generate a coordinate dataset."

    def handle(self, *args, **options):
        stations = load_fuel_stations(settings.FUEL_STATIONS_FILE)

        output_path = Path(
            settings.FUEL_STATIONS_COORDINATES_FILE
        )
        output_path.parent.mkdir(parents=True, exist_ok=True)

        records = []
        unresolved = []

        total = len(stations)

        for index, station in enumerate(stations, start=1):
            try:
                coordinates = geocode_station_address(
                    station.address,
                    station.city,
                    station.state,
                )

            except GeocodingError as exc:
                unresolved.append(
                    {
                        "station_id": station.station_id,
                        "reason": str(exc),
                    }
                )

                self.stderr.write(
                    f"Failed {station.station_id}: {exc}"
                )
                continue

            records.append(
                {
                    "station_id": station.station_id,
                    "name": station.name,
                    "address": station.address,
                    "city": station.city,
                    "state": station.state,
                    "rack_id": station.rack_id,
                    "price_per_gallon": str(
                        station.price_per_gallon
                    ),
                    "latitude": coordinates.latitude,
                    "longitude": coordinates.longitude,
                }
            )

            if index % 100 == 0 or index == total:
                self.stdout.write(
                    f"Processed {index}/{total} stations"
                )

        temporary_path = output_path.with_suffix(".tmp")

        try:
            temporary_path.write_text(
                json.dumps(records, indent=2),
                encoding="utf-8",
            )
            temporary_path.replace(output_path)

        except OSError as exc:
            raise CommandError(
                f"Could not write dataset: {exc}"
            ) from exc

        unresolved_path = output_path.with_name(
            "fuel_stations_unresolved.json"
        )

        unresolved_path.write_text(
            json.dumps(unresolved, indent=2),
            encoding="utf-8",
        )

        self.stdout.write(
            self.style.SUCCESS(
                f"Saved {len(records)} geocoded stations to {output_path}"
            )
        )

        self.stdout.write(
            self.style.WARNING(
                f"Unresolved stations: {len(unresolved)}. "
                f"See {unresolved_path}"
            )
        )
