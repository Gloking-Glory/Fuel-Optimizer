from django.urls import path

from spotter_fuel_optimizer.views import (
    HealthCheckAPIView,
    FuelOptimizationAPIView,
)


urlpatterns = [
    path(
        "health_check/",
        HealthCheckAPIView.as_view(),
        name="health-check"
    ),
    path(
        "fuel-optimization/",
        FuelOptimizationAPIView.as_view(),
        name="fuel-optimization",
    ),
]