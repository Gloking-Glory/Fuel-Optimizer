from django.conf import settings
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from spotter_fuel_optimizer.serializers import (
    FuelOptimizationRequestSerializer,
)
from spotter_fuel_optimizer.services.geocoding_service import (
    GeocodingError,
    GeocodingProviderError,
    geocode_location,
)
from spotter_fuel_optimizer.services.geocoded_station_loader import (
    load_geocoded_fuel_stations,
)
from spotter_fuel_optimizer.services.fuel_station_loader import (
    FuelStationDataError,
)
from spotter_fuel_optimizer.services.fuel_station_route_matcher import (
    match_stations_to_route,
)
from spotter_fuel_optimizer.services.route_service import (
    RouteCalculationError,
    calculate_route,
)
from spotter_fuel_optimizer.services.fuel_optimizer import (
    FuelOptimizationError,
    optimize_fuel_stops,
)


class HealthCheckAPIView(APIView):
    authentication_classes = []
    permission_classes = []

    def get(self, request):
        try:
            stations = load_geocoded_fuel_stations(
                settings.FUEL_STATIONS_COORDINATES_FILE
            )

        except FuelStationDataError:
            return Response(
                {
                    "status": "unhealthy",
                    "service": "spotter-fuel-optimizer",
                    "checks": {
                        "station_dataset": "failed",
                    },
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        return Response(
            {
                "status": "healthy",
                "service": "spotter-fuel-optimizer",
                "checks": {
                    "station_dataset": "available",
                },
                "station_count": len(stations),
            },
            status=status.HTTP_200_OK,
        )


class FuelOptimizationAPIView(APIView):
    def post(self, request):
        serializer = FuelOptimizationRequestSerializer(
            data=request.data
        )

        if not serializer.is_valid():
            return Response(
                serializer.errors,
                status=status.HTTP_400_BAD_REQUEST,
            )

        origin = serializer.validated_data["origin"]
        destination = serializer.validated_data["destination"]

        try:
            origin_coordinates = geocode_location(origin)
            destination_coordinates = geocode_location(destination)

            route = calculate_route(
                origin_coordinates.latitude,
                origin_coordinates.longitude,
                destination_coordinates.latitude,
                destination_coordinates.longitude,
            )

            stations = load_geocoded_fuel_stations(
                settings.FUEL_STATIONS_COORDINATES_FILE
            )

            matched_stations = match_stations_to_route(
                stations,
                route,
            )

            optimization = optimize_fuel_stops(
                route_distance_miles=route.distance_miles,
                stations=matched_stations.matches,
            )

        except GeocodingProviderError as exc:
            return Response(
                {"error": str(exc)},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        except GeocodingError as exc:
            return Response(
                {"error": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        except RouteCalculationError as exc:
            return Response(
                {"error": str(exc)},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        except FuelStationDataError:
            return Response(
                {"error": "Fuel station dataset is unavailable or invalid."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        except FuelOptimizationError as exc:
            return Response(
                {"error": str(exc)},
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        return Response(
            {
                "origin": origin,
                "destination": destination,
                "route": {
                    "distance_miles": route.distance_miles,
                    "duration_seconds": route.duration_seconds,
                    "geometry": route.geometry,
                },
                "fuel": {
                    "starting_gallons": str(
                        optimization.starting_fuel_gallons
                    ),
                    "ending_gallons": str(
                        optimization.ending_fuel_gallons
                    ),
                    "total_cost": str(
                        optimization.total_fuel_cost
                    ),
                },
                "stops": [
                    {
                        "station_id": stop.station.station.station_id,
                        "name": stop.station.station.name,
                        "address": stop.station.station.address,
                        "city": stop.station.station.city,
                        "state": stop.station.station.state,
                        "price_per_gallon": str(
                            stop.station.station.price_per_gallon
                        ),
                        "route_position_miles": (
                            stop.station.route_position_miles
                        ),
                        "distance_to_route_miles": (
                            stop.station.distance_to_route_miles
                        ),
                        "gallons_to_purchase": str(
                            stop.gallons_to_purchase
                        ),
                        "fuel_cost": str(stop.fuel_cost),
                    }
                    for stop in optimization.stops
                ],
            },
            status=status.HTTP_200_OK,
        )
