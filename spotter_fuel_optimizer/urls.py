from django.urls import path

from spotter_fuel_optimizer.views import (
    FuelOptimizationAPIView,
)


urlpatterns = [
    path(
        "fuel-optimization/",
        FuelOptimizationAPIView.as_view(),
        name="fuel-optimization",
    ),
]