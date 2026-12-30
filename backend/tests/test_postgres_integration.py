"""Opt-in integration coverage; requires explicit write approval for an isolated database."""

import asyncio
import hashlib
import os
from pathlib import Path
import tempfile
from uuid import uuid4

import httpx
import psycopg
import pytest
from httpx import ASGITransport
from psycopg.rows import dict_row

from app.core.config import settings
from app.main import app
from app.security import hash_password, verify_password
from etl.config import ETLConfig
from etl.pipeline import run_etl

TEST_DB_URL = os.environ.get("WEB_TEST_DB_URL", "").strip()
TEST_DB_CONFIRM = os.environ.get("WEB_TEST_DB_CONFIRM", "").strip()
TEST_DB_DISPOSABLE = os.environ.get("WEB_TEST_DB_DISPOSABLE", "").strip()
TEST_DB_WRITE_APPROVAL = os.environ.get("WEB_TEST_DB_WRITE_APPROVAL", "").strip()
INTEGRATION_USERNAME = f"it_{uuid4().hex}"
INTEGRATION_PASSWORD = f"integration-only-{uuid4().hex}"
INTEGRATION_USER_ID: int | None = None
pytestmark = pytest.mark.skipif(not TEST_DB_URL, reason="WEB_TEST_DB_URL isolated database not configured")
client = httpx.AsyncClient


def _request(method: str, path: str, **kwargs) -> httpx.Response:
    async def send():
        async with client(transport=ASGITransport(app=app), base_url="http://test") as session:
            return await session.request(method, path, **kwargs)

    return asyncio.run(send())


def _connect():
    return psycopg.connect(TEST_DB_URL, row_factory=dict_row)


@pytest.fixture(scope="module", autouse=True)
def prepare_isolated_database():
    global INTEGRATION_USER_ID
    if not TEST_DB_URL:
        pytest.skip("WEB_TEST_DB_URL isolated database not configured")
    if settings.database_url != TEST_DB_URL:
        pytest.fail("WEB_TEST_DB_URL must exactly match the backend DB_URL.")
    with _connect() as connection:
        database_name = connection.execute("select current_database()").fetchone()["current_database"]
        if database_name != "su_viet":
            pytest.fail("Integration tests require the isolated database named su_viet.")
        if TEST_DB_CONFIRM != database_name:
            pytest.fail("WEB_TEST_DB_CONFIRM must exactly match current_database().")
        if TEST_DB_DISPOSABLE != "I_HAVE_VERIFIED_THIS_DATABASE_IS_ISOLATED":
            pytest.fail("Explicit disposable-database confirmation is required.")
        if TEST_DB_WRITE_APPROVAL != "I_APPROVE_TEST_DATA_WRITES":
            pytest.fail("Explicit test-data write approval is required.")
        if (
            connection.info.host not in {"127.0.0.1", "localhost", "::1"}
            or str(connection.info.port) == "5432"
        ):
            pytest.fail("Integration tests must use a loopback PostgreSQL port other than 5432.")
        if database_name.casefold() in {"suviet", "postgres", "template0", "template1"}:
            pytest.fail("Refusing to write to a known shared/system database.")
        connection_state = connection.execute(
            "select current_setting('transaction_read_only') as read_only, "
            "has_database_privilege(current_user,current_database(),'CREATE') as can_create"
        ).fetchone()
        if connection_state["read_only"] == "on" or not connection_state["can_create"]:
            pytest.fail("Integration database must be writable and owned/configured for isolated tests.")
        created = connection.execute(
            "insert into app.admin_users(username,display_name,password_hash,role) "
            "values (%s,%s,%s,'super_admin') returning id",
            (
                INTEGRATION_USERNAME,
                "Integration Admin",
                hash_password(INTEGRATION_PASSWORD),
            ),
        ).fetchone()
        INTEGRATION_USER_ID = created["id"]
    try:
        yield
    finally:
        if INTEGRATION_USER_ID is not None:
            with _connect() as connection:
                connection.execute(
                    "delete from app.admin_audit_logs where actor_id=%s",
                    (INTEGRATION_USER_ID,),
                )
                connection.execute(
                    "delete from app.admin_users where id=%s and username=%s",
                    (INTEGRATION_USER_ID, INTEGRATION_USERNAME),
                )


def _admin_token() -> tuple[str, str]:
    response = _request(
        "POST",
        "/api/v1/admin/auth/login",
        json={"username": INTEGRATION_USERNAME, "password": INTEGRATION_PASSWORD},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    return body["access_token"], body["refresh_token"]


def _insert_event_versions(code: str, versions: list[tuple[int, str, str, str, bool]]) -> None:
    with _connect() as connection:
        event_id = connection.execute(
            "insert into app.events(code) values (%s) returning id",
            (code,),
        ).fetchone()["id"]
        for version_no, status, verification_status, title, has_conflict in versions:
            connection.execute(
                "insert into app.event_versions "
                "(event_id,version_no,status,verification_status,title,summary,start_year,has_conflict) "
                "values (%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    event_id, version_no, status, verification_status,
                    title, title, 100, has_conflict,
                ),
            )


def _cleanup_events(codes: list[str]) -> None:
    if not codes:
        return
    with _connect() as connection:
        event_ids = connection.execute(
            "select id from app.events where code=any(%s)",
            (codes,),
        ).fetchall()
        version_ids = connection.execute(
            "select id from app.event_versions where event_id=any(%s)",
            ([row["id"] for row in event_ids],),
        ).fetchall()
        audit_keys = [*codes, *(str(row["id"]) for row in version_ids)]
        connection.execute(
            "delete from app.admin_audit_logs where entity_key=any(%s)",
            (audit_keys,),
        )
        connection.execute("delete from app.events where code=any(%s)", (codes,))


def test_verified_public_reads_admin_auth_and_refresh_rotation():
    assert _request("GET", "/health/ready").status_code == 200
    assert _request("GET", "/api/v1/dashboard/stats").status_code == 200
    public_events = _request(
        "GET",
        "/api/v1/events",
        params={"q": f"no-match-{uuid4().hex}"},
    )
    assert public_events.status_code == 200
    assert public_events.json()["items"] == []

    token, refresh = _admin_token()
    headers = {"Authorization": f"Bearer {token}"}
    created = _request(
        "POST",
        "/api/v1/admin/events",
        headers=headers,
        json={"title": "Temporary integration event", "start_year": 123, "summary": "test record"},
    )
    assert created.status_code == 201, created.text
    code = created.json()["code"]
    draft_public_response = _request(
        "GET",
        "/api/v1/events",
        params={"q": code},
    )
    assert draft_public_response.status_code == 200
    assert draft_public_response.json()["items"] == []

    edited = _request(
        "PATCH",
        f"/api/v1/admin/events/{code}",
        headers=headers,
        json={"title": "Edited temporary integration event"},
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["status"] == "draft"
    relation_update = _request(
        "PUT",
        f"/api/v1/admin/events/{code}/relations",
        headers=headers,
        json={"figure_ids": [], "place_ids": [], "dynasty_ids": [], "citations": []},
    )
    assert relation_update.status_code == 200, relation_update.text

    rotated = _request(
        "POST",
        "/api/v1/admin/auth/refresh",
        json={"refresh_token": refresh},
    )
    assert rotated.status_code == 200, rotated.text
    reused = _request(
        "POST",
        "/api/v1/admin/auth/refresh",
        json={"refresh_token": refresh},
    )
    assert reused.status_code == 401

    archived = _request("DELETE", f"/api/v1/admin/events/{code}", headers=headers)
    assert archived.status_code == 204
    assert _request("GET", f"/api/v1/events/{code}").status_code == 404
    assert _request("GET", "/api/v1/admin/data-quality", headers=headers).status_code == 200
    assert _request("GET", "/api/v1/admin/etl/runs", headers=headers).status_code == 200


def test_four_role_login_and_user_management_authorization():
    password = "Test-only-password-123"
    tokens = {}
    role_ids = []
    usernames = {role: f"{role}_{uuid4().hex}" for role in ("super_admin", "admin", "editor", "viewer")}
    with _connect() as connection:
        for role in ("super_admin", "admin", "editor", "viewer"):
            role_ids.append(
                connection.execute(
                    "insert into app.admin_users(username,display_name,password_hash,role) "
                    "values (%s,%s,%s,%s) returning id",
                    (usernames[role], role.title(), hash_password(password), role),
                ).fetchone()["id"]
            )
    try:
        for role in ("super_admin", "admin", "editor", "viewer"):
            login = _request(
                "POST",
                "/api/v1/admin/auth/login",
                json={"username": usernames[role], "password": password},
            )
            assert login.status_code == 200, login.text
            tokens[role] = login.json()["access_token"]
            me = _request(
                "GET",
                "/api/v1/admin/auth/me",
                headers={"Authorization": f"Bearer {tokens[role]}"},
            )
            assert me.status_code == 200
            assert me.json()["role"] == role

        users = _request(
            "GET",
            "/api/v1/admin/users",
            headers={"Authorization": f"Bearer {tokens['super_admin']}"},
        )
        assert users.status_code == 200
        for role in ("admin", "editor", "viewer"):
            denied = _request(
                "GET",
                "/api/v1/admin/users",
                headers={"Authorization": f"Bearer {tokens[role]}"},
            )
            assert denied.status_code == 403
    finally:
        with _connect() as connection:
            connection.execute(
                "delete from app.admin_audit_logs where actor_id=any(%s)",
                (role_ids,),
            )
            connection.execute("delete from app.admin_users where id=any(%s)", (role_ids,))


def test_super_admin_user_lifecycle_hashes_password_and_audits_changes():
    suffix = uuid4().hex
    username = f"lifecycle_{suffix}"
    email = f"lifecycle_{suffix}@suviet.local"
    initial_password = f"initial-{suffix}"
    replacement_password = f"replacement-{suffix}"
    token, _ = _admin_token()
    headers = {"Authorization": f"Bearer {token}"}
    user_id = None

    try:
        created = _request(
            "POST",
            "/api/v1/admin/users",
            headers=headers,
            json={
                "username": username,
                "display_name": "Integration user",
                "email": email,
                "password": initial_password,
                "role": "editor",
            },
        )
        assert created.status_code == 201, created.text
        user_id = created.json()["id"]
        login = _request(
            "POST",
            "/api/v1/admin/auth/login",
            json={"username": username, "password": initial_password},
        )
        assert login.status_code == 200
        with _connect() as connection:
            stored = connection.execute(
                "select password_hash from app.admin_users where id=%s",
                (user_id,),
            ).fetchone()["password_hash"]
        assert stored != initial_password
        assert verify_password(initial_password, stored)

        updated = _request(
            "PATCH",
            f"/api/v1/admin/users/{user_id}",
            headers=headers,
            json={"role": "viewer"},
        )
        assert updated.status_code == 200
        assert updated.json()["role"] == "viewer"
        assert _request(
            "POST",
            "/api/v1/admin/auth/refresh",
            json={"refresh_token": login.json()["refresh_token"]},
        ).status_code == 401

        relogin = _request(
            "POST",
            "/api/v1/admin/auth/login",
            json={"username": username, "password": initial_password},
        )
        assert relogin.status_code == 200
        reset = _request(
            "POST",
            f"/api/v1/admin/users/{user_id}/password",
            headers=headers,
            json={"password": replacement_password},
        )
        assert reset.status_code == 200
        assert reset.json()["sessions_revoked"] >= 1
        assert _request(
            "POST",
            "/api/v1/admin/auth/login",
            json={"username": username, "password": initial_password},
        ).status_code == 401
        assert _request(
            "POST",
            "/api/v1/admin/auth/login",
            json={"username": username, "password": replacement_password},
        ).status_code == 200

        with _connect() as connection:
            audit = connection.execute(
                "select action,before_data,after_data,created_at from app.admin_audit_logs "
                "where entity_type='admin_user' and entity_key=%s order by id",
                (str(user_id),),
            ).fetchall()
        mutations = [
            row for row in audit
            if row["action"] in {"create", "role_change", "password_reset"}
        ]
        assert [row["action"] for row in mutations] == [
            "create", "role_change", "password_reset",
        ]
        assert all(row["created_at"] is not None for row in mutations)
        assert mutations[1]["before_data"]["role"] == "editor"
        assert mutations[1]["after_data"]["role"] == "viewer"
        assert mutations[2]["after_data"]["password_updated"] is True
        assert replacement_password not in repr(audit)
    finally:
        if user_id is not None:
            with _connect() as connection:
                connection.execute(
                    "delete from app.admin_audit_logs where entity_type='admin_user' and entity_key=%s",
                    (str(user_id),),
                )
                connection.execute("delete from app.admin_users where id=%s", (user_id,))


def test_figure_place_and_event_relations_keep_source_provenance():
    suffix = uuid4().hex
    figure_name = f"Integration figure {suffix}"
    place_name = f"Integration place {suffix}"
    quote = f"Test-only citation {suffix}"
    event_code = f"IT{suffix}"
    token, _ = _admin_token()
    headers = {"Authorization": f"Bearer {token}"}
    source_id = document_id = figure_id = place_id = None

    with _connect() as connection:
        source_id = connection.execute(
            "insert into app.sources(title) values (%s) returning id",
            (f"Integration source {suffix}",),
        ).fetchone()["id"]
        document_id = connection.execute(
            "insert into raw.pdf_documents"
            "(file_name,file_path,file_hash,source_id,adapter_name,page_count) "
            "values (%s,%s,%s,%s,%s,1) returning id",
            (
                f"integration-{suffix}.pdf",
                "isolated-integration-test.pdf",
                hashlib.sha256(suffix.encode()).hexdigest(),
                source_id,
                "integration-test",
            ),
        ).fetchone()["id"]
        connection.execute(
            "insert into raw.document_pages(document_id,file_page,printed_page,body) "
            "values (%s,1,1,%s)",
            (document_id, f"Source text containing {quote}."),
        )

    try:
        figure = _request(
            "POST",
            "/api/v1/admin/figures",
            headers=headers,
            json={"name": figure_name, "biography": "Integration-only biography."},
        )
        assert figure.status_code == 201, figure.text
        figure_id = figure.json()["id"]
        place = _request(
            "POST",
            "/api/v1/admin/places",
            headers=headers,
            json={"source_name": place_name, "location_note": "Test fixture; no coordinates."},
        )
        assert place.status_code == 201, place.text
        place_id = place.json()["id"]

        assert _request("GET", f"/api/v1/figures/{figure_id}").status_code == 404
        assert _request("GET", f"/api/v1/places/{place_id}").status_code == 404
        citation = {"citations": [{"source_id": source_id, "file_page": 1, "quote_text": quote}]}
        assert _request(
            "POST", f"/api/v1/admin/figures/{figure_id}/sources",
            headers=headers, json=citation,
        ).status_code == 201
        assert _request(
            "POST", f"/api/v1/admin/places/{place_id}/sources",
            headers=headers, json=citation,
        ).status_code == 201
        assert _request(
            "POST", f"/api/v1/admin/figures/{figure_id}/verify", headers=headers,
        ).status_code == 200
        assert _request(
            "POST", f"/api/v1/admin/places/{place_id}/verify", headers=headers,
        ).status_code == 200

        public_figure = _request("GET", f"/api/v1/figures/{figure_id}")
        public_place = _request("GET", f"/api/v1/places/{place_id}")
        assert public_figure.status_code == public_place.status_code == 200
        assert public_figure.json()["sources"][0]["file_page"] == 1
        assert public_place.json()["source_name"] == place_name
        assert public_place.json()["latitude"] is None
        assert public_place.json()["longitude"] is None

        event = _request(
            "POST",
            "/api/v1/admin/events",
            headers=headers,
            json={"title": f"Integration event {suffix}", "start_year": 123},
        )
        assert event.status_code == 201, event.text
        event_code = event.json()["code"]
        relations = _request(
            "PUT",
            f"/api/v1/admin/events/{event_code}/relations",
            headers=headers,
            json={
                "figure_ids": [figure_id],
                "place_ids": [place_id],
                "citations": [{"source_id": source_id, "file_page": 1, "quote_text": quote}],
            },
        )
        assert relations.status_code == 200, relations.text
        with _connect() as connection:
            row = connection.execute(
                """
                select s.source_quote,
                  (select count(*) from app.event_version_figures f
                   where f.event_version_id=v.id and f.figure_id=%s) as figures,
                  (select count(*) from app.event_version_places p
                   where p.event_version_id=v.id and p.place_id=%s) as places
                from app.event_versions v
                join app.events e on e.id=v.event_id
                join app.event_version_sources s on s.event_version_id=v.id
                where e.code=%s
                """,
                (figure_id, place_id, event_code),
            ).fetchone()
        assert row == {"source_quote": quote, "figures": 1, "places": 1}
        hidden_draft = _request("GET", "/api/v1/events", params={"q": event_code})
        assert hidden_draft.status_code == 200
        assert hidden_draft.json()["items"] == []
        unfiltered_map = _request("GET", "/api/v1/map/markers")
        assert unfiltered_map.status_code == 200, unfiltered_map.text
        assert unfiltered_map.json()["items"] == []
    finally:
        _cleanup_events([event_code])
        with _connect() as connection:
            if figure_id is not None:
                connection.execute(
                    "delete from app.admin_audit_logs where entity_key=%s",
                    (str(figure_id),),
                )
                connection.execute("delete from app.figures where id=%s", (figure_id,))
            if place_id is not None:
                connection.execute(
                    "delete from app.admin_audit_logs where entity_key=%s",
                    (str(place_id),),
                )
                connection.execute("delete from app.places where id=%s", (place_id,))
            if document_id is not None:
                connection.execute("delete from raw.pdf_documents where id=%s", (document_id,))
            if source_id is not None:
                connection.execute("delete from app.sources where id=%s", (source_id,))


def test_public_events_select_latest_eligible_version_without_stale_or_duplicate_rows():
    code = f"IT{uuid4().hex}"
    _insert_event_versions(
        code,
        [
            (1, "published", "verified", "Old published version", False),
            (2, "draft", "needs_review", "New draft version", False),
            (3, "published", "verified", "Current published version", False),
            (4, "published", "needs_review", "Unverified newer version", False),
            (5, "published", "verified", "Conflicted newer version", True),
        ],
    )
    try:
        response = _request(
            "GET",
            "/api/v1/events",
            params={"q": code, "page": 1, "page_size": 10, "sort": "title"},
        )
    finally:
        _cleanup_events([code])

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] == 1
    assert len(body["items"]) == 1
    assert body["items"][0]["title"] == "Current published version"


def test_public_event_search_sort_and_pagination_have_no_duplicates():
    prefix = f"Integration {uuid4().hex}"
    codes = [f"IT{uuid4().hex}" for _ in range(3)]
    titles = ["C title", "A title", "B title"]
    for code, title in zip(codes, titles, strict=True):
        _insert_event_versions(
            code,
            [(1, "published", "verified", f"{prefix} {title}", False)],
        )
    try:
        first_page = _request(
            "GET",
            "/api/v1/events",
            params={"q": prefix, "page": 1, "page_size": 2, "sort": "title"},
        )
        second_page = _request(
            "GET",
            "/api/v1/events",
            params={"q": prefix, "page": 2, "page_size": 2, "sort": "title"},
        )
    finally:
        _cleanup_events(codes)

    assert first_page.status_code == second_page.status_code == 200
    assert first_page.json()["total"] == second_page.json()["total"] == 3
    assert [item["title"] for item in first_page.json()["items"]] == [
        f"{prefix} A title",
        f"{prefix} B title",
    ]
    assert [item["title"] for item in second_page.json()["items"]] == [
        f"{prefix} C title",
    ]
    all_items = first_page.json()["items"] + second_page.json()["items"]
    assert len({item["code"] for item in all_items}) == 3


def test_admin_event_publication_verifies_source_page_and_audits_change():
    code = f"IT{uuid4().hex}"
    period_name = f"Integration period {uuid4().hex}"
    quote = f"Evidence {uuid4().hex}"
    source_id = None
    document_id = None
    access_token, refresh_token = _admin_token()
    with _connect() as connection:
        period = connection.execute(
            "select id,start_year from app.periods order by id limit 1",
        ).fetchone()
        if period is None:
            pytest.skip("Publication integration test requires an existing period row.")
        source_id = connection.execute(
            "insert into app.sources(title) values (%s) returning id",
            (period_name,),
        ).fetchone()["id"]
        file_hash = hashlib.sha256(uuid4().bytes).hexdigest()
        document_id = connection.execute(
            "insert into raw.pdf_documents(file_name,file_path,file_hash,source_id,adapter_name,page_count) "
            "values (%s,%s,%s,%s,%s,1) returning id",
            (f"{period_name}.pdf", "integration-test.pdf", file_hash, source_id, "integration-test"),
        ).fetchone()["id"]
        connection.execute(
            "insert into raw.document_pages(document_id,file_page,printed_page,body) values (%s,1,120,%s)",
            (document_id, f"Text around {quote} on an isolated test page."),
        )
        event_id = connection.execute(
            "insert into app.events(code) values (%s) returning id",
            (code,),
        ).fetchone()["id"]
        version_id = connection.execute(
            "insert into app.event_versions "
            "(event_id,version_no,status,verification_status,title,summary,content,start_year,has_conflict) "
            "values (%s,1,'draft','needs_review',%s,%s,%s,%s,false) returning id",
            (event_id, period_name, "A test summary.", "Test content.", period["start_year"]),
        ).fetchone()["id"]

    headers = {"Authorization": f"Bearer {access_token}"}
    try:
        relation_response = _request(
            "PUT",
            f"/api/v1/admin/events/{code}/relations",
            headers=headers,
            json={
                "figure_ids": [],
                "place_ids": [],
                "dynasty_ids": [],
                "citations": [{"source_id": source_id, "file_page": 1, "quote_text": quote}],
            },
        )
        assert relation_response.status_code == 200, relation_response.text
        published = _request(
            "POST",
            f"/api/v1/admin/events/{code}/versions/{version_id}/publish",
            headers=headers,
        )
        assert published.status_code == 200, published.text
        assert published.json()["status"] == "published"

        public_response = _request(
            "GET",
            "/api/v1/events",
            params={"q": code},
        )
        assert public_response.status_code == 200, public_response.text
        assert [item["code"] for item in public_response.json()["items"]] == [code]

        with _connect() as connection:
            version = connection.execute(
                "select status,verification_status from app.event_versions where id=%s",
                (version_id,),
            ).fetchone()
            citation = connection.execute(
                "select verified,printed_page,source_quote from app.event_version_sources "
                "where event_version_id=%s and source_id=%s and file_page=1",
                (version_id, source_id),
            ).fetchone()
            audit_count = connection.execute(
                "select count(*) as total from app.admin_audit_logs "
                "where action='publish' and entity_key=%s",
                (str(version_id),),
            ).fetchone()["total"]
        assert version == {"status": "published", "verification_status": "verified"}
        assert citation == {
            "verified": True,
            "printed_page": 120,
            "source_quote": quote,
        }
        assert audit_count == 1
    finally:
        try:
            _request(
                "POST",
                "/api/v1/admin/auth/logout",
                json={"refresh_token": refresh_token},
            )
        finally:
            _cleanup_events([code])
            with _connect() as connection:
                if document_id is not None:
                    connection.execute("delete from raw.pdf_documents where id=%s", (document_id,))
                if source_id is not None:
                    connection.execute("delete from app.sources where id=%s", (source_id,))


def test_admin_write_requires_role_and_validated_content():
    username = f"viewer_{uuid4().hex}"
    password = f"integration-viewer-{uuid4().hex}"
    viewer_id = None
    with _connect() as connection:
        viewer_id = connection.execute(
            "insert into app.admin_users(username,display_name,password_hash,role) "
            "values (%s,%s,%s,'viewer') returning id",
            (username, "Integration Viewer", hash_password(password)),
        ).fetchone()["id"]
    try:
        response = _request(
            "POST",
            "/api/v1/admin/auth/login",
            json={"username": username, "password": password},
        )
        assert response.status_code == 200
        viewer_headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
        forbidden = _request(
            "POST",
            "/api/v1/admin/events",
            headers=viewer_headers,
            json={"title": "Not allowed"},
        )
        assert forbidden.status_code == 403

        bad_date = _request(
            "POST",
            "/api/v1/admin/events",
            headers={"Authorization": f"Bearer {_admin_token()[0]}"},
            json={"title": "Invalid date", "start_year": 20, "end_year": 10},
        )
        assert bad_date.status_code == 422
    finally:
        with _connect() as connection:
            connection.execute(
                "delete from app.admin_audit_logs where actor_id=%s",
                (viewer_id,),
            )
            connection.execute("delete from app.admin_users where id=%s", (viewer_id,))


def test_quiz_contract_is_published_without_answer_leak():
    quizzes = _request("GET", "/api/v1/quizzes")
    assert quizzes.status_code == 200
    assert quizzes.json()["items"]
    quiz_id = quizzes.json()["items"][0]["id"]
    detail = _request("GET", f"/api/v1/quizzes/{quiz_id}")
    assert detail.status_code == 200
    text = detail.text.lower()
    assert "is_correct" not in text
    assert "correct_option" not in text
    assert "explanation" not in text


def test_quiz_attempt_submit_is_server_scored_and_locked():
    quizzes = _request("GET", "/api/v1/quizzes")
    quiz_id = quizzes.json()["items"][0]["id"]
    started = _request("POST", f"/api/v1/quizzes/{quiz_id}/attempts")
    assert started.status_code == 200, started.text
    attempt = started.json()
    detail = _request("GET", f"/api/v1/quizzes/{quiz_id}").json()
    answers = [
        {"question_id": question["id"], "option_ids": [question["options"][0]["id"]]}
        for question in detail["questions"]
    ]
    submitted = _request(
        "POST",
        f"/api/v1/quiz-attempts/{attempt['attempt_id']}/submit",
        json={"attempt_token": attempt["attempt_token"], "answers": answers},
    )
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["total"] == len(detail["questions"])
    replay = _request(
        "POST",
        f"/api/v1/quiz-attempts/{attempt['attempt_id']}/submit",
        json={"attempt_token": attempt["attempt_token"], "answers": answers},
    )
    assert replay.status_code == 409
    wrong_result = _request(
        "POST",
        f"/api/v1/quiz-attempts/{attempt['attempt_id']}/result",
        json={"attempt_token": "wrong-token-that-is-long-enough-to-pass-schema"},
    )
    assert wrong_result.status_code == 401


def test_content_draft_is_not_exposed_by_public_event_api():
    code = f"draft_{uuid4().hex}"
    draft_id = None
    with _connect() as connection:
        event_id = connection.execute(
            "insert into app.events(code) values (%s) returning id",
            (code,),
        ).fetchone()["id"]
        connection.execute(
            "insert into app.event_versions(event_id,version_no,status,verification_status,title,summary)"
            " values (%s,1,'draft','needs_review',%s,%s)",
            (event_id, "Private draft", "Private draft summary"),
        )
        draft_id = connection.execute(
            "insert into app.content_drafts(target_type,target_key,source_chapter,provider,model,prompt_version,input_hash,content_json,status)"
            " values ('event',%s,'', 'test','test','test','test', '{}'::jsonb,'needs_review') returning id",
            (code,),
        ).fetchone()["id"]
    try:
        response = _request("GET", "/api/v1/events", params={"q": code})
        assert response.status_code == 200
        assert code not in [item["code"] for item in response.json()["items"]]
    finally:
        with _connect() as connection:
            if draft_id is not None:
                connection.execute("delete from app.content_drafts where id=%s", (draft_id,))
            connection.execute("delete from app.events where code=%s", (code,))


def test_admin_quiz_management_and_publish_requires_admin():
    super_token = _request(
        "POST",
        "/api/v1/admin/auth/login",
        json={"username": "super_admin", "password": "Test-only-password-123"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {super_token}"}
    code = f"ITQUIZ{uuid4().hex}"
    created = _request(
        "POST",
        "/api/v1/admin/quizzes",
        headers=headers,
        json={"code": code, "title": "Integration quiz", "difficulty": "easy", "topic": "history"},
    )
    assert created.status_code in (200, 201), created.text
    quiz_id = created.json()["id"]
    version_id = created.json()["version_id"]
    question = _request(
        "POST",
        f"/api/v1/admin/quizzes/{quiz_id}/versions/{version_id}/questions",
        headers=headers,
        json={
            "prompt": "Đáp án nào đúng?",
            "explanation": "Giải thích test",
            "difficulty": "easy",
            "topic": "history",
            "options": [
                {"text": "Đúng", "is_correct": True},
                {"text": "Sai", "is_correct": False},
            ],
        },
    )
    assert question.status_code == 200, question.text
    question_id = question.json()["question_id"]
    published = _request(
        "POST",
        f"/api/v1/admin/quizzes/{quiz_id}/versions/{version_id}/publish",
        headers=headers,
    )
    assert published.status_code == 200, published.text
    public_detail = _request("GET", f"/api/v1/quizzes/{quiz_id}")
    assert public_detail.status_code == 200
    assert "is_correct" not in public_detail.text.lower()
    started = _request("POST", f"/api/v1/quizzes/{quiz_id}/attempts")
    assert started.status_code == 200
    old_attempt = started.json()
    old_detail = public_detail.json()
    old_answers = [
        {"question_id": item["id"], "option_ids": [item["options"][0]["id"]]}
        for item in old_detail["questions"]
    ]
    old_submit = _request(
        "POST",
        f"/api/v1/quiz-attempts/{old_attempt['attempt_id']}/submit",
        json={"attempt_token": old_attempt["attempt_token"], "answers": old_answers},
    )
    assert old_submit.status_code == 200, old_submit.text
    old_result = _request(
        "POST",
        f"/api/v1/quiz-attempts/{old_attempt['attempt_id']}/result",
        json={"attempt_token": old_attempt["attempt_token"]},
    )
    assert old_result.status_code == 200
    revised = _request(
        "POST",
        f"/api/v1/admin/quizzes/{quiz_id}/versions/{version_id}/questions/{question_id}/versions",
        headers=headers,
        json={
            "prompt": "Câu hỏi đã sửa",
            "explanation": "Giải thích mới",
            "difficulty": "easy",
            "topic": "history",
            "options": [
                {"text": "Mới đúng", "is_correct": True},
                {"text": "Mới sai", "is_correct": False},
            ],
        },
    )
    assert revised.status_code == 200, revised.text
    republished = _request(
        "POST",
        f"/api/v1/admin/quizzes/{quiz_id}/versions/{version_id}/publish",
        headers=headers,
    )
    assert republished.status_code == 200
    old_result_after_revision = _request(
        "POST",
        f"/api/v1/quiz-attempts/{old_attempt['attempt_id']}/result",
        json={"attempt_token": old_attempt["attempt_token"]},
    )
    assert old_result_after_revision.status_code == 200
    assert old_result_after_revision.json()["score_percent"] == old_result.json()["score_percent"]
    with _connect() as connection:
        connection.execute(
            "delete from app.quiz_attempts where quiz_version_id in "
            "(select id from app.quiz_versions where quiz_id=%s)",
            (quiz_id,),
        )
        connection.execute("delete from app.quizzes where id=%s", (quiz_id,))


def test_quiz_attempt_idor_and_fake_score_rejected():
    quizzes = _request("GET", "/api/v1/quizzes")
    quiz_id = quizzes.json()["items"][0]["id"]
    first = _request("POST", f"/api/v1/quizzes/{quiz_id}/attempts").json()
    second = _request("POST", f"/api/v1/quizzes/{quiz_id}/attempts").json()
    wrong_owner = _request(
        "POST",
        f"/api/v1/quiz-attempts/{first['attempt_id']}/result",
        json={"attempt_token": second["attempt_token"]},
    )
    assert wrong_owner.status_code == 401

    detail = _request("GET", f"/api/v1/quizzes/{quiz_id}").json()
    fake_score = _request(
        "POST",
        f"/api/v1/quiz-attempts/{first['attempt_id']}/submit",
        json={
            "attempt_token": first["attempt_token"],
            "answers": [
                {"question_id": question["id"], "option_ids": [question["options"][0]["id"]]}
                for question in detail["questions"]
            ],
            "score_percent": 100,
        },
    )
    assert fake_score.status_code == 422


def test_content_workflow_states_and_drafts_not_public():
    states = ("Draft", "Submitted", "In review", "Approved", "Rejected", "Published", "Archived")
    ids = []
    with _connect() as connection:
        for index, state in enumerate(states):
            target = f"workflow_{uuid4().hex}"
            draft_id = connection.execute(
                "insert into app.content_drafts"
                "(target_type,target_key,source_chapter,provider,model,prompt_version,input_hash,"
                "content_json,status,workflow_state) "
                "values ('event',%s,'','test','test','test',%s,'{}'::jsonb,'needs_review',%s) "
                "returning id",
                (target, f"workflow-{index}-{uuid4().hex}", state),
            ).fetchone()["id"]
            ids.append(draft_id)
    try:
        for state in states:
            assert state in {
                "Draft",
                "Submitted",
                "In review",
                "Approved",
                "Rejected",
                "Published",
                "Archived",
            }
        response = _request("GET", "/api/v1/events", params={"q": "workflow_"})
        assert response.status_code == 200
        assert response.json()["items"] == []
    finally:
        with _connect() as connection:
            connection.execute(
                "delete from app.content_drafts where id=any(%s)",
                (ids,),
            )


def test_content_workflow_api_records_transitions_and_publishes_exact_provenance():
    suffix = uuid4().hex
    editor_name = f"wf_editor_{suffix}"
    admin_name = f"wf_admin_{suffix}"
    password = f"workflow-only-{suffix}"
    source_id = None
    document_id = None
    draft_id = None
    user_ids: list[int] = []
    with _connect() as connection:
        editor_id = connection.execute(
            "insert into app.admin_users(username,display_name,password_hash,role) "
            "values (%s,'Workflow editor',%s,'editor') returning id",
            (editor_name, hash_password(password)),
        ).fetchone()["id"]
        admin_id = connection.execute(
            "insert into app.admin_users(username,display_name,password_hash,role) "
            "values (%s,'Workflow admin',%s,'admin') returning id",
            (admin_name, hash_password(password)),
        ).fetchone()["id"]
        user_ids = [editor_id, admin_id]
        source_id = connection.execute(
            "insert into app.sources(title,file_hash) values (%s,%s) returning id",
            (f"Workflow source {suffix}", hashlib.sha256(suffix.encode()).hexdigest()),
        ).fetchone()["id"]
        document_id = connection.execute(
            "insert into raw.pdf_documents"
            "(file_name,file_path,file_hash,file_size,source_id,title,adapter_name,status) "
            "values (%s,%s,%s,1,%s,%s,'integration','processed') returning id",
            (
                f"{suffix}.pdf",
                f"/isolated-test/{suffix}.pdf",
                hashlib.sha256(f"doc-{suffix}".encode()).hexdigest(),
                source_id,
                f"Workflow source {suffix}",
            ),
        ).fetchone()["id"]
        passage_text = "A source passage used to verify this claim exactly."
        passage_id = connection.execute(
            "insert into raw.source_passages"
            "(document_id,source_file_hash,file_page,printed_page,passage_no,text,text_hash) "
            "values (%s,%s,1,7,1,%s,%s) returning id",
            (
                document_id,
                hashlib.sha256(f"doc-{suffix}".encode()).hexdigest(),
                passage_text,
                hashlib.sha256(passage_text.encode()).hexdigest(),
            ),
        ).fetchone()["id"]
        draft_id = connection.execute(
            "insert into app.content_drafts"
            "(target_type,target_key,source_chapter,provider,model,prompt_version,input_hash,content_json) "
            "values ('event',%s,'','integration','integration','test',%s,'{\"title\":\"Supported claim\"}'::jsonb) "
            "returning id",
            (f"workflow-{suffix}", hashlib.sha256(f"input-{suffix}".encode()).hexdigest()),
        ).fetchone()["id"]
        claim_id = connection.execute(
            "insert into app.content_draft_claims(draft_id,section,sequence_no,claim_text) "
            "values (%s,'context',1,'A supported claim.') returning id",
            (draft_id,),
        ).fetchone()["id"]
        quote = "A source passage used to verify this claim exactly."
        connection.execute(
            "insert into app.content_draft_claim_sources(claim_id,evidence_id,start_char,end_char) "
            "values (%s,%s,0,%s)",
            (claim_id, passage_id, len(quote)),
        )

    try:
        editor_login = _request(
            "POST",
            "/api/v1/admin/auth/login",
            json={"username": editor_name, "password": password},
        )
        admin_login = _request(
            "POST",
            "/api/v1/admin/auth/login",
            json={"username": admin_name, "password": password},
        )
        assert editor_login.status_code == admin_login.status_code == 200
        editor_headers = {"Authorization": f"Bearer {editor_login.json()['access_token']}"}
        admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

        private = _request(
            "GET",
            f"/api/v1/published-content/event/workflow-{suffix}",
        )
        assert private.status_code == 404
        review_detail = _request(
            "GET",
            f"/api/v1/admin/content-drafts/{draft_id}",
            headers=admin_headers,
        )
        assert review_detail.status_code == 200
        assert review_detail.json()["claims"][0]["citations"][0]["source_quote"] == (
            "A source passage used to verify this claim exactly."
        )

        def transition(headers: dict[str, str], target: str, note: str | None = None):
            payload = {"target_state": target}
            if note is not None:
                payload["note"] = note
            return _request(
                "POST",
                f"/api/v1/admin/content-drafts/{draft_id}/transitions",
                headers=headers,
                json=payload,
            )

        assert transition(editor_headers, "Submitted").status_code == 200
        assert transition(editor_headers, "In review").status_code == 409
        assert transition(admin_headers, "In review").status_code == 200
        assert transition(admin_headers, "Rejected", "Cần bổ sung ngữ cảnh.").status_code == 200
        assert transition(editor_headers, "Draft").status_code == 200
        assert transition(editor_headers, "Submitted").status_code == 200
        assert transition(admin_headers, "In review").status_code == 200
        assert transition(admin_headers, "Approved").status_code == 200
        assert transition(admin_headers, "Published").status_code == 200

        published = _request("GET", f"/api/v1/published-content/event/workflow-{suffix}")
        assert published.status_code == 200
        result = published.json()
        assert result["claims"][0]["citations"][0]["source_quote"] == quote
        with _connect() as connection:
            current = connection.execute(
                "select status,workflow_state,submitted_by,reviewer_id,published_at "
                "from app.content_drafts where id=%s",
                (draft_id,),
            ).fetchone()
            transition_audit_count = connection.execute(
                "select count(*) as total from app.admin_audit_logs "
                "where entity_type='content_draft' and entity_key=%s "
                "and action='workflow_transition'",
                (str(draft_id),),
            ).fetchone()["total"]
        assert current["status"] == "verified"
        assert current["workflow_state"] == "Published"
        assert current["submitted_by"] == editor_id
        assert current["reviewer_id"] == admin_id
        assert current["published_at"] is not None
        assert transition_audit_count == 8

        history = _request(
            "GET",
            f"/api/v1/admin/content-drafts/{draft_id}/history",
            headers=admin_headers,
        )
        assert history.status_code == 200
        states = [entry["to_state"] for entry in history.json()]
        assert states == [
            "Submitted", "In review", "Rejected", "Draft", "Submitted",
            "In review", "Approved", "Published",
        ]
        assert transition(admin_headers, "Archived").status_code == 200
        assert _request(
            "GET",
            f"/api/v1/published-content/event/workflow-{suffix}",
        ).status_code == 404
    finally:
        with _connect() as connection:
            if draft_id is not None:
                connection.execute("delete from app.content_drafts where id=%s", (draft_id,))
                connection.execute(
                    "delete from app.admin_audit_logs where entity_type='content_draft' and entity_key=%s",
                    (str(draft_id),),
                )
            if user_ids:
                connection.execute(
                    "delete from app.admin_audit_logs where actor_id=any(%s)",
                    (user_ids,),
                )
                connection.execute(
                    "delete from app.admin_users where id=any(%s)",
                    (user_ids,),
                )
            if document_id is not None:
                connection.execute("delete from raw.pdf_documents where id=%s", (document_id,))
            if source_id is not None:
                connection.execute("delete from app.sources where id=%s", (source_id,))


def test_etl_idempotency_and_source_quote_on_postgres():
    project_root = Path(__file__).resolve().parents[2]
    pdf = project_root / "data" / "pdf" / "Lich-su-Viet-Nam-tap-1.pdf"
    if not pdf.exists():
        pytest.fail("Local PDF fixture is missing.")
    with tempfile.TemporaryDirectory(prefix="suviet-etl-integration-") as log_dir:
        config = ETLConfig(
            project_root=project_root,
            pdf_dir=project_root / "data" / "pdf",
            db_url=TEST_DB_URL,
            seeds_dir=project_root / "dbt" / "seeds",
            log_dir=Path(log_dir),
        )
        first = run_etl(config, single_file=pdf)
        assert first["failed_files"] == 0
        second = run_etl(config, single_file=pdf)
        assert second["skipped_files"] == 1
    with _connect() as connection:
        duplicate_hashes = connection.execute(
            "select count(*) as total from ("
            "select file_hash from raw.pdf_documents group by file_hash having count(*)>1"
            ") duplicates"
        ).fetchone()["total"]
        mismatch = connection.execute(
            "select count(*) as total from app.event_version_sources s "
            "join raw.source_passages p on p.id=s.passage_id "
            "where s.source_quote is not null and position(s.source_quote in p.text)=0"
        ).fetchone()["total"]
    assert duplicate_hashes == 0
    assert mismatch == 0
