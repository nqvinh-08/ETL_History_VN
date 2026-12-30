import asyncio
from unittest.mock import Mock

import httpx
import psycopg
from httpx import ASGITransport

from app import db as db_module
from app.db import get_db
from app.main import app


def request(path: str, **kwargs) -> httpx.Response:
    async def send():
        async with httpx.AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            return await client.get(path, **kwargs)

    return asyncio.run(send())


def test_public_events_returns_200_empty_page_with_consistent_metadata():
    connection = Mock()
    connection.execute.side_effect = [
        Mock(fetchone=Mock(return_value={"total": 0})),
        Mock(fetchall=Mock(return_value=[])),
    ]
    app.dependency_overrides[get_db] = lambda: connection
    try:
        response = request("/api/v1/events", params={"page": 2, "page_size": 5})
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 0, "page": 2, "page_size": 5}
    assert connection.execute.call_args_list[1].args[1][-2:] == [5, 5]


def test_public_events_validates_populated_response_shape():
    event = {
        "code": "event-1",
        "title": "Test event",
        "summary": None,
        "start_year": 10,
        "end_year": 11,
        "date_text": "10–11",
        "date_certainty": "approximate",
        "event_type": None,
        "location_text": None,
        "figures": [{"id": 1, "name": "Figure"}],
        "places": [],
    }
    connection = Mock()
    connection.execute.side_effect = [
        Mock(fetchone=Mock(return_value={"total": 1})),
        Mock(fetchall=Mock(return_value=[event])),
    ]
    app.dependency_overrides[get_db] = lambda: connection
    try:
        response = request("/api/v1/events")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["items"] == [event]
    assert response.json()["total"] == 1


def test_public_events_search_sort_and_pagination_use_same_filters_for_count_and_rows():
    connection = Mock()
    connection.execute.side_effect = [
        Mock(fetchone=Mock(return_value={"total": 7})),
        Mock(fetchall=Mock(return_value=[])),
    ]
    app.dependency_overrides[get_db] = lambda: connection
    try:
        response = request(
            "/api/v1/events",
            params={
                "page": 2,
                "page_size": 5,
                "q": "delta",
                "year_from": 10,
                "year_to": 20,
                "event_type": "battle",
                "sort": "title",
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 7, "page": 2, "page_size": 5}
    count_sql, count_params = connection.execute.call_args_list[0].args
    page_sql, page_params = connection.execute.call_args_list[1].args
    assert "v.title ilike %s" in count_sql
    assert "v.start_year >= %s" in count_sql and "v.start_year <= %s" in count_sql
    assert "v.event_type=%s" in count_sql
    assert "select distinct on (v.event_id) v.*" in page_sql
    assert "v.status = 'published'" in page_sql
    assert "v.verification_status = 'verified'" in page_sql
    assert "not v.has_conflict" in page_sql
    assert "join current_versions v on v.event_id = e.id" in page_sql
    assert "e.admin_archived_at is null" in page_sql
    assert "order by v.title asc, e.code" in page_sql
    assert count_params == ["%delta%"] * 4 + [10, 20, "battle"]
    assert page_params == ["%delta%"] * 4 + [10, 20, "battle", 5, 5]


def test_unknown_api_route_has_an_endpoint_not_found_error_code():
    response = request("/api/v1/not-a-real-route")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "endpoint_not_found"
    assert response.json()["error"]["message"] == "Not Found"


def test_missing_public_event_has_a_resource_not_found_error_code():
    connection = Mock()
    connection.execute.return_value.fetchone.return_value = None
    app.dependency_overrides[get_db] = lambda: connection
    try:
        response = request("/api/v1/events/missing-event")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "resource_not_found"
    assert response.json()["error"]["message"] == "Không tìm thấy sự kiện đã xác minh."


def test_public_event_detail_returns_current_version_and_relation_shape():
    event = {
        "code": "event-1",
        "title": "Test event",
        "summary": None,
        "content": "Verified text",
        "start_year": 10,
        "date_certainty": "exact",
    }
    connection = Mock()
    connection.execute.side_effect = [
        Mock(fetchone=Mock(return_value=event)),
        Mock(fetchone=Mock(return_value={"id": 4})),
        *[Mock(fetchall=Mock(return_value=[])) for _ in range(5)],
    ]
    app.dependency_overrides[get_db] = lambda: connection
    try:
        response = request("/api/v1/events/event-1")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["code"] == "event-1"
    assert response.json()["content"] == "Verified text"
    assert response.json()["figures"] == []
    assert response.json()["places"] == []
    assert response.json()["sources"] == []
    assert response.json()["timeline"] == []
    detail_sql = connection.execute.call_args_list[0].args[0]
    assert "select distinct on (v.event_id) v.*" in detail_sql
    assert "v.status = 'published'" in detail_sql
    assert "v.verification_status = 'verified'" in detail_sql
    assert "not v.has_conflict" in detail_sql
    assert "order by v.event_id, v.version_no desc, v.id desc" in detail_sql
    assert "e.admin_archived_at is null" in detail_sql


def test_missing_database_column_is_reported_as_schema_mismatch(monkeypatch):
    class MissingColumnConnection:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def execute(self, *_args):
            raise psycopg.errors.UndefinedColumn(
                "column e.admin_archived_at does not exist"
            )

    monkeypatch.setattr(
        db_module.psycopg,
        "connect",
        lambda *_args, **_kwargs: MissingColumnConnection(),
    )
    response = request("/api/v1/events")

    assert response.status_code == 503
    assert "migration" in response.json()["error"]["message"].lower()
    assert response.json()["error"]["code"] == "database_schema_mismatch"


def test_missing_database_table_is_reported_as_schema_mismatch(monkeypatch):
    class MissingTableConnection:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def execute(self, *_args):
            raise psycopg.errors.UndefinedTable("relation app.events does not exist")

    monkeypatch.setattr(
        db_module.psycopg,
        "connect",
        lambda *_args, **_kwargs: MissingTableConnection(),
    )
    response = request("/api/v1/events")

    assert response.status_code == 503
    assert "migration" in response.json()["error"]["message"].lower()
    assert response.json()["error"]["code"] == "database_schema_mismatch"


def test_database_connection_failure_is_distinct_and_does_not_expose_exception(monkeypatch):
    def fail_connect(*_args, **_kwargs):
        raise psycopg.OperationalError("connection details must not reach the response")

    monkeypatch.setattr(db_module.psycopg, "connect", fail_connect)
    response = request("/api/v1/events")

    assert response.status_code == 503
    assert response.json()["error"]["message"] == "Database hiện không khả dụng."
    assert response.json()["error"]["code"] == "database_unavailable"
    assert "connection details" not in response.text


def test_admin_events_require_authentication_without_querying_database():
    app.dependency_overrides[get_db] = lambda: Mock()
    try:
        response = request("/api/v1/admin/events")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


def test_public_content_lookup_returns_not_found_for_any_nonpublished_draft():
    connection = Mock()
    connection.execute.return_value.fetchone.return_value = None
    app.dependency_overrides[get_db] = lambda: connection
    try:
        response = request("/api/v1/published-content/event/private-draft")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 404
    query, params = connection.execute.call_args.args
    assert "workflow_state='Published'" in query
    assert "status='verified'" in query
    assert params == ("event", "private-draft")


def test_map_marker_query_uses_selected_year_and_verified_place_provenance():
    connection = Mock()
    connection.execute.return_value.fetchall.return_value = []
    app.dependency_overrides[get_db] = lambda: connection
    try:
        response = request("/api/v1/map/markers", params={"year": 1200})
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json() == {
        "items": [],
        "year": 1200,
        "geographic_boundaries_available": False,
    }
    query, params = connection.execute.call_args.args
    assert "v.start_year<=%s" in query
    assert "coalesce(v.end_year,v.start_year)>=%s" in query
    assert "ps.verification_status='verified'" in query
    assert params == (1200, 1200, 1200, 1200)
