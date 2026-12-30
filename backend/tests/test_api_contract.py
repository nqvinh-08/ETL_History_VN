import asyncio
from unittest.mock import Mock

import httpx
from httpx import ASGITransport

from app.main import app
from app.db import get_db


def request(method: str, path: str, **kwargs) -> httpx.Response:
    async def send():
        async with httpx.AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            return await client.request(method, path, **kwargs)

    return asyncio.run(send())


def test_live_health_does_not_require_database():
    response = request("GET", "/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert response.headers["x-frame-options"] == "DENY"
    assert "camera=()" in response.headers["permissions-policy"]


def test_ready_health_rejects_database_without_current_web_migration():
    connection = Mock()
    connection.execute.return_value.fetchone.return_value = None
    app.dependency_overrides[get_db] = lambda: connection
    try:
        response = request("GET", "/health/ready")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    assert response.json()["error"]["message"] == "Cơ sở dữ liệu chưa có migration web 010."
    assert response.json()["error"]["code"] == "database_schema_mismatch"


def test_versioned_api_contract_is_published():
    response = request("GET", "/openapi.json")
    assert response.status_code == 200
    paths = response.json()["paths"]

    for path in (
        "/api/v1/dashboard/stats",
        "/api/v1/events",
        "/api/v1/figures",
        "/api/v1/places",
        "/api/v1/timeline",
        "/api/v1/sources",
        "/api/v1/search",
        "/api/v1/admin/auth/login",
        "/api/v1/admin/data-quality",
        "/api/v1/admin/etl/runs",
    ):
        assert path in paths

    event_parameters = {
        parameter["name"]
        for parameter in paths["/api/v1/events"]["get"]["parameters"]
    }
    assert event_parameters == {
        "page", "page_size", "q", "year_from", "year_to", "place_id", "figure_id",
        "event_type", "status", "sort",
    }
    event_detail_schema = paths["/api/v1/events/{code}"]["get"]["responses"]["200"]
    assert event_detail_schema["content"]["application/json"]["schema"]["$ref"].endswith(
        "/PublicEventDetail"
    )


def test_request_validation_does_not_echo_sensitive_input():
    connection = Mock()
    app.dependency_overrides[get_db] = lambda: connection
    try:
        response = request("GET", "/api/v1/search", params={"q": ""})
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"
    assert "details" in response.json()["error"]
