from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient


def test_health_check_returns_healthy_status():
    client = APIClient()
    response = client.get(reverse("health-check"), secure=True)

    assert response.status_code == status.HTTP_200_OK
    assert response.data == {
        "status": "healthy",
        "service": "spotter-fuel-optimizer",
    }
