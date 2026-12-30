import asyncio
from unittest.mock import Mock

import httpx
from httpx import ASGITransport

from app.db import get_db
from app.main import app


def request(method: str, path: str, **kwargs) -> httpx.Response:
    async def send():
        async with httpx.AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            return await client.request(method, path, **kwargs)

    return asyncio.run(send())


def test_event_relation_contract_uses_existing_relation_schema():
    connection = Mock()
    connection.execute.return_value.fetchall.return_value = [
        {
            "relation_type": "precedes",
            "related_event_code": "event-2",
            "related_event_title": "Second",
            "evidence_text": "Chronology evidence",
            "source_id": 3,
            "printed_page": 12,
            "file_page": 14,
        }
    ]
    app.dependency_overrides[get_db] = lambda: connection
    try:
        response = request("GET", "/api/v1/relations/events/event-1")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()[0]["citation"] == {
        "source_id": 3,
        "printed_page": 12,
        "file_page": 14,
    }


def test_quiz_list_contract_is_executable_not_501():
    connection = Mock()
    connection.execute.return_value.fetchone.return_value = {"total": 1}
    connection.execute.return_value.fetchall.return_value = [
        {"id": 1, "title": "Quiz test", "difficulty": "easy", "topic": "history", "status": "published"}
    ]
    app.dependency_overrides[get_db] = lambda: connection
    try:
        response = request("GET", "/api/v1/quizzes")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["items"][0]["title"] == "Quiz test"


def test_old_quiz_submit_route_is_not_exposed():
    response = request(
        "POST",
        "/api/v1/quizzes/1/submit",
        json={"quiz_id": 1, "answers": [{"question_id": 1, "option_ids": [2]}]},
    )

    assert response.status_code == 404
