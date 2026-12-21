import pytest
from app.main import app, settings
from fastapi.testclient import TestClient

client = TestClient(app)


@pytest.mark.parametrize("route", ["/health", "/api/v1/health"])
def test_health(route):
    response = client.get(route)
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_missing_endpoint():
    response = client.get("/api/missing-endpoint")
    assert response.status_code == 404
    assert response.json()["error"]["status"] == 404


def test_origin():
    for origin in [*settings.cors_origins, "https://example.invalid"]:
        response = client.get("/health", headers={"Origin": origin})
        assert response.headers.get("access-control-allow-origin") == (
            origin if origin in settings.cors_origins else None
        )
