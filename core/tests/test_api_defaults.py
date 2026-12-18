"""DRF defaults, checked with a test-only API view. S0 has no real API endpoints."""

import pytest
from django.conf import settings
from django.test import Client
from django.urls import path
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User


class EchoView(APIView):
    def get(self, request):
        return Response({"user": request.user.email})

    def post(self, request):
        return Response({"received": True})


urlpatterns = [path("api/echo/", EchoView.as_view())]

pytestmark = [pytest.mark.urls(__name__), pytest.mark.django_db]


@pytest.fixture
def user():
    return User.objects.create_user("buyer@example.com", "a-Long-test-passw0rd")


def test_anonymous_requests_are_refused(client):
    response = client.get("/api/echo/")
    assert response.status_code == 403
    assert response.json() == {"detail": "Authentication credentials were not provided."}


def test_session_login_is_accepted(client, user):
    client.force_login(user)
    response = client.get("/api/echo/", HTTP_ACCEPT="application/json")
    assert response.status_code == 200
    assert response.json() == {"user": "buyer@example.com"}


def test_unsafe_methods_need_a_csrf_token(user):
    client = Client(enforce_csrf_checks=True)
    client.force_login(user)
    refused = client.post("/api/echo/", {}, content_type="application/json")
    assert refused.status_code == 403
    assert "CSRF" in refused.json()["detail"]

    # Django accepts the unmasked 32-character secret in both the cookie and the header.
    token = "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6"
    client.cookies[settings.CSRF_COOKIE_NAME] = token
    accepted = client.post(
        "/api/echo/", {}, content_type="application/json", HTTP_X_CSRFTOKEN=token
    )
    assert accepted.status_code == 200


def test_browsable_api_is_on_in_development(client, user):
    client.force_login(user)
    response = client.get("/api/echo/", HTTP_ACCEPT="text/html")
    assert response["Content-Type"].startswith("text/html")
