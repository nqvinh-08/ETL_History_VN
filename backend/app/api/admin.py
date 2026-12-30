"""Protected admin API. Writes are transactional, versioned/overlaid, and audited."""

from datetime import UTC, datetime
import hashlib
import logging
import unicodedata
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from psycopg import Connection
from psycopg.types.json import Jsonb

from app.content_workflow import validate_draft_workflow_transition
from app.core.config import settings
from app.db import get_db
from app.login_rate_limit import LoginRateLimiter
from app.schemas import (
    AdminPasswordUpdate,
    ContentDraftTransition,
    EventWrite,
    EntitySourcesWrite,
    EventRelationsWrite,
    FigureCreate,
    FigureWrite,
    LoginRequest,
    PlaceCreate,
    PlaceWrite,
    QuizCreateAdmin,
    QuizQuestionCreate,
    RefreshRequest,
    UserCreate,
    UserUpdate,
)
from app.security import (
    ADMIN_ROLES,
    READ_ROLES,
    SUPER_ADMIN_ROLE,
    WRITE_ROLES,
    get_current_admin,
    hash_password,
    hash_refresh_token,
    issue_access_token,
    issue_refresh_token,
    require_roles,
    verify_password,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["admin"])
login_attempt_limiter = LoginRateLimiter(
    account_max_attempts=settings.login_account_max_attempts,
    ip_max_attempts=settings.login_ip_max_attempts,
    window_seconds=settings.login_window_seconds,
    block_seconds=settings.login_block_seconds,
)

EVENT_FIELDS = (
    "title", "summary", "content", "start_year", "start_month", "start_day",
    "end_year", "end_month", "end_day", "date_text", "date_certainty",
    "other_names", "event_type", "location_text", "context", "root_cause",
    "direct_cause", "objectives", "forces", "direct_result", "long_term_impact",
    "historical_significance", "historical_lessons", "period_text",
)
AUDIT_SENSITIVE_KEYS = {
    "password",
    "password_hash",
    "passwordhash",
    "token",
    "tokenhash",
    "token_hash",
    "tokendigest",
    "access_token",
    "accesstoken",
    "refresh_token",
    "refreshtoken",
    "jwt",
    "jwtsecretkey",
    "authorization",
    "api_key",
    "apikey",
    "secret",
}


def _redact_audit_data(value):
    if isinstance(value, dict):
        return {
            key: _redact_audit_data(item)
            for key, item in value.items()
            if "".join(character for character in str(key).casefold() if character.isalnum())
            not in AUDIT_SENSITIVE_KEYS
        }
    if isinstance(value, (list, tuple)):
        return [_redact_audit_data(item) for item in value]
    return value


def _audit(
    connection: Connection,
    request: Request,
    actor: dict,
    action: str,
    entity_type: str,
    entity_key: str,
    before: dict | None,
    after: dict | None,
) -> None:
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent", "")[:500]
    connection.execute(
        "insert into app.admin_audit_logs "
        "(actor_id, action, entity_type, entity_key, before_data, after_data, remote_addr, user_agent) "
        "values (%s,%s,%s,%s,%s,%s,%s,%s)",
        (
            actor["id"], action, entity_type, entity_key,
            Jsonb(_redact_audit_data(before)) if before is not None else None,
            Jsonb(_redact_audit_data(after)) if after is not None else None,
            client_ip, user_agent,
        ),
    )


def _validated_source_pages(connection: Connection, citations: list) -> dict[tuple[int, int], int | None]:
    pairs = [(item.source_id, item.file_page) for item in citations]
    if len(set(pairs)) != len(pairs):
        raise HTTPException(status_code=422, detail="Danh sách có source/page bị lặp.")
    if not pairs:
        return {}
    values_sql = ",".join(["(%s,%s)"] * len(pairs))
    params = [value for pair in pairs for value in pair]
    rows = connection.execute(
        "select d.source_id,p.file_page,p.printed_page,p.body,p.footnotes "
        "from raw.pdf_documents d join raw.document_pages p on p.document_id=d.id "
        f"where (d.source_id,p.file_page) in ({values_sql})",
        params,
    ).fetchall()
    pages = {(row["source_id"], row["file_page"]): row for row in rows}
    if len(pages) != len(pairs):
        raise HTTPException(status_code=422, detail="Có nguồn hoặc số trang không tồn tại trong dữ liệu PDF.")
    for citation in citations:
        page = pages[(citation.source_id, citation.file_page)]
        quote = " ".join(unicodedata.normalize("NFC", citation.quote_text).split())
        searchable_page = " ".join(
            unicodedata.normalize("NFC", (page["body"] or "") + "\n" + (page["footnotes"] or "")).split()
        )
        if quote not in searchable_page:
            raise HTTPException(
                status_code=422,
                detail=f"Quote không khớp nguyên văn trang PDF file_page={citation.file_page}.",
            )
    return {
        key: row["printed_page"]
        for key, row in pages.items()
    }


def _draft_claims_with_evidence(connection: Connection, draft_id: int) -> tuple[list[dict], list[str]]:
    claims = connection.execute(
        "select id,section,sequence_no,claim_text from app.content_draft_claims "
        "where draft_id=%s order by section,sequence_no,id",
        (draft_id,),
    ).fetchall()
    claim_map = {
        row["id"]: {**row, "citations": []}
        for row in claims
    }
    if not claim_map:
        return [], ["Bản nháp chưa có claim để kiểm chứng."]
    citations = connection.execute(
        """
        select cs.claim_id,cs.start_char,cs.end_char,sp.text as passage_text,
          sp.file_page,sp.printed_page,sp.document_id,d.source_id,s.title as source_title
        from app.content_draft_claim_sources cs
        join app.content_draft_claims c on c.id=cs.claim_id
        join raw.source_passages sp on sp.id=cs.evidence_id
        join raw.pdf_documents d on d.id=sp.document_id
        join app.sources s on s.id=d.source_id
        where c.draft_id=%s
        order by c.section,c.sequence_no,cs.start_char,cs.end_char
        """,
        (draft_id,),
    ).fetchall()
    errors: list[str] = []
    for citation in citations:
        claim = claim_map[citation["claim_id"]]
        text = citation["passage_text"]
        start = citation["start_char"]
        end = citation["end_char"]
        if start < 0 or end <= start or end > len(text) or not text[start:end].strip():
            errors.append(f"Claim {claim['id']} có khoảng trích dẫn không hợp lệ.")
            continue
        claim["citations"].append({
            "source_id": citation["source_id"],
            "source_title": citation["source_title"],
            "document_id": citation["document_id"],
            "file_page": citation["file_page"],
            "printed_page": citation["printed_page"],
            "source_quote": text[start:end],
        })
    for claim in claim_map.values():
        if not claim["citations"]:
            errors.append(f"Claim {claim['id']} chưa có trích dẫn hợp lệ.")
    return list(claim_map.values()), errors


def _validate_entity_ids(
    connection: Connection,
    table: str,
    ids: list[int],
    *,
    active_only: bool = True,
) -> None:
    if len(set(ids)) != len(ids):
        raise HTTPException(status_code=422, detail="Danh sách ID có phần tử bị lặp.")
    if not ids:
        return
    if table not in {"figures", "places", "dynasties"}:
        raise ValueError("Unsupported relation table.")
    active_clause = " and admin_archived_at is null" if active_only and table != "dynasties" else ""
    rows = connection.execute(
        f"select id from app.{table} where id=any(%s){active_clause}",
        (ids,),
    ).fetchall()
    if len(rows) != len(ids):
        raise HTTPException(status_code=422, detail=f"Có ID không tồn tại trong app.{table}.")


def _tokens(connection: Connection, user: dict) -> dict:
    refresh, expires_at = issue_refresh_token()
    connection.execute(
        "insert into app.admin_refresh_tokens(token_hash,user_id,expires_at) values (%s,%s,%s)",
        (hash_refresh_token(refresh), user["id"], expires_at),
    )
    return {
        "access_token": issue_access_token(user),
        "refresh_token": refresh,
        "token_type": "bearer",
    }


@router.post("/auth/login")
def login(payload: LoginRequest, request: Request, connection: Connection = Depends(get_db)):
    client_ip = request.client.host if request.client else "unknown"
    username = payload.username.strip()
    if login_attempt_limiter.is_limited(client_ip, username):
        raise HTTPException(status_code=429, detail="Quá nhiều lần thử đăng nhập. Vui lòng thử lại sau.")
    user = connection.execute(
        "select id, username, display_name, role, password_hash, is_active "
        "from app.admin_users where lower(username)=lower(%s)",
        (username,),
    ).fetchone()
    if user is None or not user["is_active"] or not verify_password(payload.password, user["password_hash"]):
        login_attempt_limiter.record_failure(client_ip, username)
        logger.warning(
            "Admin login failed",
            extra={
                "client_ip": client_ip,
                "username_fingerprint": hashlib.sha256(username.casefold().encode()).hexdigest()[:12],
            },
        )
        raise HTTPException(status_code=401, detail="Tên đăng nhập hoặc mật khẩu không đúng.")
    login_attempt_limiter.record_success(client_ip, username)
    if user["role"] == "viewer":
        raise HTTPException(status_code=403, detail="Tài khoản người dùng (viewer) không có quyền truy cập trang quản trị.")
    public_user = {key: user[key] for key in ("id", "username", "display_name", "role")}
    connection.execute(
        "update app.admin_users set last_login_at=now() where id=%s",
        (user["id"],),
    )
    _audit(connection, request, user, "login", "admin_user", str(user["id"]), None, None)
    return {**_tokens(connection, public_user), "user": public_user}


@router.post("/auth/refresh")
def refresh(payload: RefreshRequest, connection: Connection = Depends(get_db)):
    token_hash = hash_refresh_token(payload.refresh_token)
    with connection.transaction():
        stored = connection.execute(
            "select t.user_id, u.username, u.display_name, u.role, u.is_active "
            "from app.admin_refresh_tokens t "
            "join app.admin_users u on u.id=t.user_id "
            "where t.token_hash=%s and t.revoked_at is null and t.expires_at>now() "
            "for update of t",
            (token_hash,),
        ).fetchone()
        if stored is None or not stored["is_active"]:
            raise HTTPException(status_code=401, detail="Refresh token không hợp lệ hoặc đã hết hạn.")
        connection.execute(
            "update app.admin_refresh_tokens set revoked_at=now() where token_hash=%s",
            (token_hash,),
        )
        user = {
            "id": stored["user_id"],
            "username": stored["username"],
            "display_name": stored["display_name"],
            "role": stored["role"],
        }
        return {**_tokens(connection, user), "user": user}


@router.post("/auth/logout")
def logout(
    payload: RefreshRequest,
    request: Request,
    connection: Connection = Depends(get_db),
):
    with connection.transaction():
        token = connection.execute(
            "select t.user_id,u.username,u.display_name,u.role "
            "from app.admin_refresh_tokens t "
            "join app.admin_users u on u.id=t.user_id "
            "where t.token_hash=%s for update of t",
            (hash_refresh_token(payload.refresh_token),),
        ).fetchone()
        if token is not None:
            connection.execute(
                "update app.admin_refresh_tokens set revoked_at=coalesce(revoked_at,now()) "
                "where token_hash=%s",
                (hash_refresh_token(payload.refresh_token),),
            )
            _audit(
                connection,
                request,
                {"id": token["user_id"]},
                "logout",
                "admin_user",
                str(token["user_id"]),
                None,
                None,
            )
    return Response(status_code=204)


@router.get("/auth/me")
def who_am_i(user: dict = Depends(get_current_admin)):
    if user["role"] == "viewer":
        raise HTTPException(status_code=403, detail="Tài khoản người dùng (viewer) không có quyền truy cập trang quản trị.")
    return {key: user[key] for key in ("id", "username", "display_name", "role")}


@router.get("/dashboard", dependencies=[Depends(require_roles(*READ_ROLES))])
def admin_dashboard(connection: Connection = Depends(get_db)):
    return connection.execute(
        """
        with latest as (
          select distinct on (event_id) * from app.event_versions
          order by event_id, version_no desc, id desc
        )
        select
          (select count(*) from app.events where admin_archived_at is null) as events,
          (select count(*) from latest where status='published'
             and verification_status='verified' and not has_conflict) as verified_events,
          (select count(*) from app.figures where admin_archived_at is null) as figures,
          (select count(*) from app.places where admin_archived_at is null) as places,
          (select count(*) from app.sources) as sources,
          (select count(*) from app.events where admin_archived_at is null) as total_events,
          (select count(*) from latest where status='draft' or verification_status!='verified') as needs_review,
          (select count(*) from app.admin_users where is_active) as active_admin_users,
          (select count(*) from raw.etl_runs) as etl_runs
        """
    ).fetchone()


@router.get("/data-quality", dependencies=[Depends(require_roles(*READ_ROLES))])
def data_quality(connection: Connection = Depends(get_db)):
    event_metrics = connection.execute(
        """
        with latest as (
          select distinct on (event_id) * from app.event_versions
          order by event_id, version_no desc, id desc
        )
        select
          count(*) filter (where status='published' and verification_status='verified'
                            and not has_conflict) as verified_events,
          count(*) filter (where start_year is null and coalesce(period_text,'')='') as missing_time,
          count(*) filter (where not exists (
            select 1 from app.event_version_places p where p.event_version_id=latest.id
          )) as missing_place,
          count(*) filter (where not exists (
            select 1 from app.event_version_figures f where f.event_version_id=latest.id
          )) as missing_figure,
          count(*) filter (where not exists (
            select 1 from app.event_version_sources s where s.event_version_id=latest.id
          )) as missing_source,
          count(*) filter (where verification_status!='verified' or has_conflict) as needs_review
        from latest
        """
    ).fetchone()
    figure_metrics = connection.execute(
        "select count(*) filter (where coalesce(trim(biography),'')='') as missing_biography, "
        "count(*) filter (where verification_status!='verified') as needs_review, "
        "count(*) as total from app.figures where admin_archived_at is null"
    ).fetchone()
    place_metrics = connection.execute(
        "select count(*) filter (where latitude is null or longitude is null) as missing_coordinates, "
        "count(*) filter (where verification_status!='verified') as needs_review, "
        "count(*) as total from app.places where admin_archived_at is null"
    ).fetchone()
    duplicates = connection.execute(
        "select (select count(*) from (select lower(name) from app.figures group by lower(name) "
        "having count(*)>1) f) + "
        "(select count(*) from (select lower(source_name) from app.places group by lower(source_name) "
        "having count(*)>1) p) as duplicate_name_groups"
    ).fetchone()
    return {
        "events": event_metrics,
        "figures": figure_metrics,
        "places": place_metrics,
        "duplicate_name_groups": duplicates["duplicate_name_groups"],
        "note": "Các số liệu là bộ đếm heuristic; không tự sửa hoặc xóa dữ liệu.",
    }


@router.get("/map", dependencies=[Depends(require_roles(*READ_ROLES))])
def admin_map(connection: Connection = Depends(get_db)):
    places = connection.execute(
        "select id, source_name, latitude, longitude, region, verification_status, "
        "admin_override_status, admin_overrides "
        "from app.places where admin_archived_at is null order by source_name"
    ).fetchall()
    unmapped_events = connection.execute(
        """
        with latest as (
          select distinct on (event_id) * from app.event_versions
          where status='published' and verification_status='verified' and not has_conflict
          order by event_id, version_no desc, id desc
        )
        select count(*) as total from latest v
        where not exists (
          select 1 from app.event_version_places vp
          join app.places p on p.id=vp.place_id
          where vp.event_version_id=v.id and p.latitude is not null and p.longitude is not null
        )
        """
    ).fetchone()["total"]
    return {
        "places": places,
        "events_without_coordinate": unmapped_events,
        "geographic_boundaries_available": False,
    }


@router.get("/events", dependencies=[Depends(require_roles(*READ_ROLES))])
def admin_events(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    q: str | None = None,
    connection: Connection = Depends(get_db),
):
    filters: list[str] = []
    params: list = []
    if q:
        filters.append("(e.code ilike %s or v.title ilike %s)")
        params.extend([f"%{q.strip()}%"] * 2)
    where = "where " + " and ".join(filters) if filters else ""
    count = connection.execute(
        f"select count(*) as total from app.events e "
        f"left join lateral (select title from app.event_versions "
        f"where event_id=e.id order by version_no desc limit 1) v on true {where}",
        params,
    ).fetchone()["total"]
    rows = connection.execute(
        f"""
        select e.id, e.code, e.admin_archived_at, v.id as version_id, v.version_no,
          v.title, v.start_year, v.end_year, v.status, v.verification_status,
          v.has_conflict
        from app.events e
        left join lateral (
          select * from app.event_versions where event_id=e.id
          order by version_no desc, id desc limit 1
        ) v on true
        {where}
        order by v.start_year nulls last, e.code
        limit %s offset %s
        """,
        [*params, page_size, (page - 1) * page_size],
    ).fetchall()
    return {"items": rows, "total": count, "page": page, "page_size": page_size}


@router.get("/events/{code}", dependencies=[Depends(require_roles(*READ_ROLES))])
def admin_event(code: str, connection: Connection = Depends(get_db)):
    event = connection.execute(
        "select e.id as event_id, e.code, e.admin_archived_at, v.* from app.events e "
        "left join lateral (select * from app.event_versions where event_id=e.id "
        "order by version_no desc, id desc limit 1) v on true where e.code=%s",
        (code,),
    ).fetchone()
    if event is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy sự kiện.")
    return event


def _create_version(
    connection: Connection,
    event_id: int,
    version_no: int,
    old: dict | None,
    changes: dict,
) -> int:
    values = {field: (old.get(field) if old else None) for field in EVENT_FIELDS}
    values.update(changes)
    if not values.get("title"):
        raise HTTPException(status_code=422, detail="Sự kiện cần có tiêu đề.")
    columns = ["event_id", "version_no", "status", "verification_status", "has_conflict", *EVENT_FIELDS]
    values_list = [
        event_id, version_no, "draft", "needs_review",
        bool(old.get("has_conflict")) if old else False,
        *(values[field] for field in EVENT_FIELDS),
    ]
    placeholders = ",".join(["%s"] * len(columns))
    new_id = connection.execute(
        f"insert into app.event_versions ({','.join(columns)}) values ({placeholders}) returning id",
        values_list,
    ).fetchone()["id"]
    if old is not None:
        old_id = old["id"]
        connection.execute(
            "insert into app.event_version_sources(event_version_id,source_id,printed_page,file_page,verified) "
            "select %s,source_id,printed_page,file_page,false from app.event_version_sources "
            "where event_version_id=%s",
            (new_id, old_id),
        )
        connection.execute(
            "insert into app.event_version_figures(event_version_id,figure_id,role_note) "
            "select %s,figure_id,role_note from app.event_version_figures where event_version_id=%s",
            (new_id, old_id),
        )
        connection.execute(
            "insert into app.event_version_places(event_version_id,place_id,name_in_source) "
            "select %s,place_id,name_in_source from app.event_version_places where event_version_id=%s",
            (new_id, old_id),
        )
        connection.execute(
            "insert into app.event_version_dynasties(event_version_id,dynasty_id) "
            "select %s,dynasty_id from app.event_version_dynasties where event_version_id=%s",
            (new_id, old_id),
        )
        connection.execute(
            """
            insert into app.event_timelines(
              event_version_id, sequence_no, time_text, start_year, start_month, start_day,
              end_year, location, details, raw_excerpt, normalized_summary, participants,
              participant_roles, key_actions, forces, stage_result, source_id, printed_page,
              file_page, verification_status
            )
            select %s, sequence_no, time_text, start_year, start_month, start_day,
              end_year, location, details, raw_excerpt, normalized_summary, participants,
              participant_roles, key_actions, forces, stage_result, source_id, printed_page,
              file_page, 'needs_review'
            from app.event_timelines where event_version_id=%s
            """,
            (new_id, old_id),
        )
    return new_id


@router.post("/events", status_code=201)
def create_event(
    payload: EventWrite,
    request: Request,
    connection: Connection = Depends(get_db),
    user: dict = Depends(require_roles(*WRITE_ROLES)),
):
    code = "ADM_" + uuid4().hex
    values = payload.model_dump()
    with connection.transaction():
        event_id = connection.execute(
            "insert into app.events(code) values (%s) returning id",
            (code,),
        ).fetchone()["id"]
        version_id = _create_version(connection, event_id, 1, None, values)
        _audit(
            connection, request, user, "create", "event", code, None,
            {"version_id": version_id, **values},
        )
    return {"code": code, "version_id": version_id, "status": "draft"}


@router.patch("/events/{code}")
@router.put("/events/{code}")
def update_event(
    code: str,
    payload: EventWrite,
    request: Request,
    connection: Connection = Depends(get_db),
    user: dict = Depends(require_roles(*WRITE_ROLES)),
):
    with connection.transaction():
        event = connection.execute(
            "select id, admin_archived_at from app.events where code=%s for update",
            (code,),
        ).fetchone()
        if event is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy sự kiện.")
        old = connection.execute(
            "select * from app.event_versions where event_id=%s "
            "order by version_no desc, id desc limit 1",
            (event["id"],),
        ).fetchone()
        if old is None:
            raise HTTPException(status_code=409, detail="Sự kiện chưa có phiên bản để hiệu chỉnh.")
        changes = payload.model_dump(exclude_unset=True)
        if not changes:
            raise HTTPException(status_code=422, detail="Không có trường nào được gửi để cập nhật.")
        version_id = _create_version(
            connection, event["id"], old["version_no"] + 1, old, changes,
        )
        _audit(
            connection, request, user, "version", "event", code,
            {key: old.get(key) for key in changes},
            {"version_id": version_id, **changes, "status": "draft"},
        )
    return {"code": code, "version_id": version_id, "status": "draft", "needs_review": True}


@router.put("/events/{code}/relations")
def update_event_relations(
    code: str,
    payload: EventRelationsWrite,
    request: Request,
    connection: Connection = Depends(get_db),
    user: dict = Depends(require_roles(*WRITE_ROLES)),
):
    pages = _validated_source_pages(connection, payload.citations)
    _validate_entity_ids(connection, "figures", payload.figure_ids)
    _validate_entity_ids(connection, "places", payload.place_ids)
    _validate_entity_ids(connection, "dynasties", payload.dynasty_ids, active_only=False)
    with connection.transaction():
        latest = connection.execute(
            """
            select v.id, v.status from app.events e
            join lateral (
              select id,status from app.event_versions where event_id=e.id
              order by version_no desc,id desc limit 1
            ) v on true
            where e.code=%s and e.admin_archived_at is null
            for update of e
            """,
            (code,),
        ).fetchone()
        if latest is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy sự kiện.")
        if latest["status"] not in ("draft", "pending"):
            raise HTTPException(
                status_code=409,
                detail="Hãy tạo phiên bản nháp mới trước khi sửa liên kết của sự kiện đã xuất bản.",
            )
        version_id = latest["id"]
        before = {
            "figure_ids": [row["figure_id"] for row in connection.execute(
                "select figure_id from app.event_version_figures where event_version_id=%s",
                (version_id,),
            ).fetchall()],
            "place_ids": [row["place_id"] for row in connection.execute(
                "select place_id from app.event_version_places where event_version_id=%s",
                (version_id,),
            ).fetchall()],
            "dynasty_ids": [row["dynasty_id"] for row in connection.execute(
                "select dynasty_id from app.event_version_dynasties where event_version_id=%s",
                (version_id,),
            ).fetchall()],
            "citations": [dict(row) for row in connection.execute(
                "select source_id,printed_page,file_page,source_quote from app.event_version_sources "
                "where event_version_id=%s",
                (version_id,),
            ).fetchall()],
        }
        connection.execute("delete from app.event_version_figures where event_version_id=%s", (version_id,))
        connection.execute("delete from app.event_version_places where event_version_id=%s", (version_id,))
        connection.execute("delete from app.event_version_dynasties where event_version_id=%s", (version_id,))
        connection.execute("delete from app.event_version_sources where event_version_id=%s", (version_id,))
        for figure_id in payload.figure_ids:
            connection.execute(
                "insert into app.event_version_figures(event_version_id,figure_id) values (%s,%s)",
                (version_id, figure_id),
            )
        for place_id in payload.place_ids:
            connection.execute(
                "insert into app.event_version_places(event_version_id,place_id) values (%s,%s)",
                (version_id, place_id),
            )
        for dynasty_id in payload.dynasty_ids:
            connection.execute(
                "insert into app.event_version_dynasties(event_version_id,dynasty_id) values (%s,%s)",
                (version_id, dynasty_id),
            )
        for citation in payload.citations:
            connection.execute(
                "insert into app.event_version_sources"
                "(event_version_id,source_id,printed_page,file_page,source_quote,verified) "
                "values (%s,%s,%s,%s,%s,false)",
                (
                    version_id, citation.source_id,
                    pages[(citation.source_id, citation.file_page)],
                    citation.file_page,
                    citation.quote_text.strip(),
                ),
            )
        connection.execute(
            "update app.event_versions set status='draft',verification_status='needs_review',"
            "published_at=null where id=%s",
            (version_id,),
        )
        after = payload.model_dump()
        _audit(
            connection, request, user, "update_relations", "event_version",
            str(version_id), before, after,
        )
    return {"code": code, "version_id": version_id, "needs_review": True}


@router.post("/figures/{figure_id}/sources", status_code=201)
def add_figure_sources(
    figure_id: int, payload: EntitySourcesWrite, request: Request,
    connection: Connection = Depends(get_db),
    user: dict = Depends(require_roles(*WRITE_ROLES)),
):
    pages = _validated_source_pages(connection, payload.citations)
    with connection.transaction():
        figure = connection.execute(
            "select id,name from app.figures where id=%s and admin_archived_at is null for update",
            (figure_id,),
        ).fetchone()
        if figure is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhân vật.")
        for citation in payload.citations:
            connection.execute(
                """
                insert into app.figure_sources
                  (figure_id,source_id,printed_page,file_page,quote_text,verification_status)
                values (%s,%s,%s,%s,%s,'needs_review')
                on conflict (figure_id,source_id,file_page) do update set
                  printed_page=excluded.printed_page, quote_text=excluded.quote_text,
                  verification_status='needs_review'
                """,
                (
                    figure_id, citation.source_id,
                    pages[(citation.source_id, citation.file_page)],
                    citation.file_page, citation.quote_text.strip(),
                ),
            )
        _audit(
            connection, request, user, "add_sources", "figure", str(figure_id), None,
            {"citations": [item.model_dump() for item in payload.citations]},
        )
    return {"figure_id": figure_id, "citations_added": len(payload.citations), "needs_review": True}


@router.post("/figures/{figure_id}/verify")
def verify_figure(
    figure_id: int, request: Request, connection: Connection = Depends(get_db),
    user: dict = Depends(require_roles(*ADMIN_ROLES)),
):
    with connection.transaction():
        figure = connection.execute(
            "select id,name,birth_year,death_year,biography,historical_role,contributions,"
            "verification_status from app.figures where id=%s and admin_archived_at is null for update",
            (figure_id,),
        ).fetchone()
        if figure is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhân vật.")
        if (
            figure["birth_year"] is not None and figure["death_year"] is not None
            and figure["birth_year"] > figure["death_year"]
        ):
            raise HTTPException(status_code=422, detail="Năm sinh lớn hơn năm mất.")
        if not (figure["biography"] or figure["historical_role"] or figure["contributions"]):
            raise HTTPException(status_code=422, detail="Nhân vật chưa có nội dung cần duyệt.")
        evidence = connection.execute(
            "select count(*) as total, count(*) filter (where coalesce(trim(quote_text),'')!='') as quoted "
            "from app.figure_sources where figure_id=%s",
            (figure_id,),
        ).fetchone()
        if evidence["total"] == 0 or evidence["total"] != evidence["quoted"]:
            raise HTTPException(status_code=422, detail="Cần citation có quote trước khi xác minh.")
        connection.execute(
            "update app.figure_sources set verification_status='verified' where figure_id=%s",
            (figure_id,),
        )
        connection.execute(
            "update app.figures set verification_status='verified' where id=%s",
            (figure_id,),
        )
        _audit(
            connection, request, user, "verify", "figure", str(figure_id),
            {"verification_status": figure["verification_status"]},
            {"verification_status": "verified"},
        )
    return {"id": figure_id, "verification_status": "verified"}


@router.delete("/events/{code}", status_code=204)
def archive_event(
    code: str,
    request: Request,
    connection: Connection = Depends(get_db),
    user: dict = Depends(require_roles(*ADMIN_ROLES)),
):
    with connection.transaction():
        row = connection.execute(
            "select admin_archived_at from app.events where code=%s for update",
            (code,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy sự kiện.")
        connection.execute(
            "update app.events set admin_archived_at=coalesce(admin_archived_at,now()) where code=%s",
            (code,),
        )
        _audit(
            connection, request, user, "archive", "event", code,
            {"admin_archived_at": row["admin_archived_at"]},
            {"admin_archived_at": datetime.now(UTC).isoformat()},
        )
    return Response(status_code=204)


@router.post("/events/{code}/restore")
def restore_event(
    code: str, request: Request, connection: Connection = Depends(get_db),
    user: dict = Depends(require_roles(*ADMIN_ROLES)),
):
    with connection.transaction():
        row = connection.execute(
            "select admin_archived_at from app.events where code=%s for update",
            (code,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy sự kiện.")
        connection.execute("update app.events set admin_archived_at=null where code=%s", (code,))
        _audit(
            connection, request, user, "restore", "event", code,
            {"admin_archived_at": row["admin_archived_at"]},
            {"admin_archived_at": None},
        )
    return {"code": code, "archived": False}


@router.post("/events/{code}/versions/{version_id}/publish")
def publish_event_version(
    code: str,
    version_id: int,
    request: Request,
    connection: Connection = Depends(get_db),
    user: dict = Depends(require_roles(*ADMIN_ROLES)),
):
    with connection.transaction():
        version = connection.execute(
            "select e.id as event_id,e.admin_archived_at,v.* "
            "from app.events e join app.event_versions v on v.event_id=e.id "
            "where e.code=%s and v.id=%s for update of v",
            (code, version_id),
        ).fetchone()
        if version is None or version["admin_archived_at"] is not None:
            raise HTTPException(status_code=404, detail="Không tìm thấy phiên bản có thể duyệt.")
        if version["has_conflict"]:
            raise HTTPException(status_code=409, detail="Còn mâu thuẫn dữ liệu; chưa thể xuất bản.")
        if not version["title"] or not (version["summary"] or version["content"]):
            raise HTTPException(status_code=422, detail="Cần có tiêu đề và nội dung/tóm tắt.")
        if version["start_year"] is None and not (version["date_text"] or version["period_text"]):
            raise HTTPException(status_code=422, detail="Thiếu mốc năm hoặc mô tả thời gian.")
        for label in ("start_year", "end_year"):
            year = version[label]
            if year is not None:
                exists = connection.execute(
                    "select 1 from app.periods where %s between start_year and end_year limit 1",
                    (year,),
                ).fetchone()
                if exists is None:
                    raise HTTPException(
                        status_code=422,
                        detail=f"{label} chưa khớp với thời kỳ trong app.periods.",
                    )
        citation_state = connection.execute(
            """
            select count(*) as citation_count,
              count(*) filter (where exists (
                select 1 from raw.pdf_documents d
                join raw.document_pages p on p.document_id=d.id
                where d.source_id=s.source_id and p.file_page=s.file_page
              )) as valid_pages
            from app.event_version_sources s where s.event_version_id=%s
            """,
            (version_id,),
        ).fetchone()
        if citation_state["citation_count"] == 0 or citation_state["valid_pages"] != citation_state["citation_count"]:
            raise HTTPException(status_code=422, detail="Cần nguồn và trang PDF đối chiếu được.")
        connection.execute(
            "update app.event_version_sources set verified=true where event_version_id=%s",
            (version_id,),
        )
        connection.execute(
            "update app.event_timelines set verification_status='verified' where event_version_id=%s",
            (version_id,),
        )
        connection.execute(
            "update app.event_versions set status='published',verification_status='verified',"
            "published_at=coalesce(published_at,now()) where id=%s",
            (version_id,),
        )
        _audit(
            connection, request, user, "publish", "event_version", str(version_id),
            {"status": version["status"], "verification_status": version["verification_status"]},
            {"status": "published", "verification_status": "verified", "code": code},
        )
    return {"code": code, "version_id": version_id, "status": "published"}


def _admin_entity_page(connection: Connection, table: str, page: int, page_size: int, q: str | None):
    # Table and searchable columns are chosen only from these internal constants.
    definitions = {
        "figures": ("app.figures", "id, name, verification_status, admin_override_status, admin_archived_at, admin_overrides", "name"),
        "places": ("app.places", "id, source_name as name, latitude, longitude, region, verification_status, admin_override_status, admin_archived_at, admin_overrides", "source_name"),
    }
    relation, columns, search_column = definitions[table]
    params: list = []
    where = ""
    if q:
        where = f"where {search_column} ilike %s"
        params.append(f"%{q.strip()}%")
    total = connection.execute(
        f"select count(*) as total from {relation} {where}",
        params,
    ).fetchone()["total"]
    rows = connection.execute(
        f"select {columns} from {relation} {where} order by {search_column} "
        "limit %s offset %s",
        [*params, page_size, (page - 1) * page_size],
    ).fetchall()
    return {"items": rows, "total": total, "page": page, "page_size": page_size}


@router.get("/figures", dependencies=[Depends(require_roles(*READ_ROLES))])
def admin_figures(
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
    q: str | None = None, connection: Connection = Depends(get_db),
):
    return _admin_entity_page(connection, "figures", page, page_size, q)


@router.post("/figures", status_code=201)
def create_figure(
    payload: FigureCreate, request: Request, connection: Connection = Depends(get_db),
    user: dict = Depends(require_roles(*WRITE_ROLES)),
):
    columns = ["name", *FigureWrite.model_fields.keys()]
    data = payload.model_dump(exclude={"name"})
    values = [payload.name, *[data[field] for field in FigureWrite.model_fields]]
    with connection.transaction():
        row = connection.execute(
            f"insert into app.figures ({','.join(columns)}) "
            f"values ({','.join(['%s'] * len(columns))}) returning id, name",
            values,
        ).fetchone()
        _audit(connection, request, user, "create", "figure", str(row["id"]), None, row)
    return row


@router.patch("/figures/{figure_id}")
@router.put("/figures/{figure_id}")
def update_figure(
    figure_id: int, payload: FigureWrite, request: Request,
    connection: Connection = Depends(get_db),
    user: dict = Depends(require_roles(*WRITE_ROLES)),
):
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=422, detail="Không có trường nào được gửi để cập nhật.")
    with connection.transaction():
        current = connection.execute(
            "select id, name, admin_overrides, admin_override_status from app.figures "
            "where id=%s and admin_archived_at is null for update",
            (figure_id,),
        ).fetchone()
        if current is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhân vật.")
        connection.execute(
            "update app.figures set admin_overrides=coalesce(admin_overrides,'{}'::jsonb) || %s, "
            "admin_override_status='needs_review' where id=%s",
            (Jsonb(changes), figure_id),
        )
        connection.execute(
            "update app.figure_sources set verification_status='needs_review' where figure_id=%s",
            (figure_id,),
        )
        _audit(
            connection, request, user, "edit_override", "figure", str(figure_id),
            {"admin_overrides": current["admin_overrides"]},
            {"admin_overrides": {**(current["admin_overrides"] or {}), **changes},
             "admin_override_status": "needs_review"},
        )
    return {"id": figure_id, "admin_override_status": "needs_review"}


@router.post("/figures/{figure_id}/overrides/verify")
def verify_figure_override(
    figure_id: int, request: Request, connection: Connection = Depends(get_db),
    user: dict = Depends(require_roles(*ADMIN_ROLES)),
):
    with connection.transaction():
        row = connection.execute(
            "select admin_overrides, admin_override_status from app.figures where id=%s for update",
            (figure_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhân vật.")
        if not row["admin_overrides"]:
            raise HTTPException(status_code=409, detail="Không có nội dung hiệu chỉnh để xác minh.")
        evidence = connection.execute(
            "select count(*) as total, "
            "count(*) filter (where verification_status='verified' and coalesce(trim(quote_text),'')!='') as verified "
            "from app.figure_sources where figure_id=%s",
            (figure_id,),
        ).fetchone()
        if evidence["total"] == 0 or evidence["total"] != evidence["verified"]:
            raise HTTPException(status_code=422, detail="Cần ít nhất một nguồn đã xác minh cho hiệu chỉnh.")
        connection.execute(
            "update app.figures set admin_override_status='verified' where id=%s",
            (figure_id,),
        )
        _audit(
            connection, request, user, "verify_override", "figure", str(figure_id),
            {"admin_override_status": row["admin_override_status"]},
            {"admin_override_status": "verified"},
        )
    return {"id": figure_id, "admin_override_status": "verified"}


@router.delete("/figures/{figure_id}", status_code=204)
def archive_figure(
    figure_id: int, request: Request, connection: Connection = Depends(get_db),
    user: dict = Depends(require_roles(*ADMIN_ROLES)),
):
    with connection.transaction():
        row = connection.execute(
            "select admin_archived_at from app.figures where id=%s for update",
            (figure_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhân vật.")
        connection.execute(
            "update app.figures set admin_archived_at=coalesce(admin_archived_at,now()) where id=%s",
            (figure_id,),
        )
        _audit(connection, request, user, "archive", "figure", str(figure_id),
               {"admin_archived_at": row["admin_archived_at"]}, {"admin_archived_at": "archived"})
    return Response(status_code=204)


@router.get("/places", dependencies=[Depends(require_roles(*READ_ROLES))])
def admin_places(
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
    q: str | None = None, connection: Connection = Depends(get_db),
):
    return _admin_entity_page(connection, "places", page, page_size, q)


@router.post("/places", status_code=201)
def create_place(
    payload: PlaceCreate, request: Request, connection: Connection = Depends(get_db),
    user: dict = Depends(require_roles(*WRITE_ROLES)),
):
    with connection.transaction():
        row = connection.execute(
            "insert into app.places(source_name,latitude,longitude,location_note,region,historical_description) "
            "values (%s,%s,%s,%s,%s,%s) returning id, source_name",
            (
                payload.source_name, payload.latitude, payload.longitude, payload.location_note,
                payload.region, payload.historical_description,
            ),
        ).fetchone()
        _audit(connection, request, user, "create", "place", str(row["id"]), None, row)
    return row


@router.patch("/places/{place_id}")
@router.put("/places/{place_id}")
def update_place(
    place_id: int, payload: PlaceWrite, request: Request,
    connection: Connection = Depends(get_db),
    user: dict = Depends(require_roles(*WRITE_ROLES)),
):
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=422, detail="Không có trường nào được gửi để cập nhật.")
    with connection.transaction():
        current = connection.execute(
            "select id, source_name, admin_overrides, admin_override_status from app.places "
            "where id=%s and admin_archived_at is null for update",
            (place_id,),
        ).fetchone()
        if current is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy địa điểm.")
        connection.execute(
            "update app.places set admin_overrides=coalesce(admin_overrides,'{}'::jsonb) || %s, "
            "admin_override_status='needs_review' where id=%s",
            (Jsonb(changes), place_id),
        )
        connection.execute(
            "update app.place_sources set verification_status='needs_review' where place_id=%s",
            (place_id,),
        )
        _audit(
            connection, request, user, "edit_override", "place", str(place_id),
            {"admin_overrides": current["admin_overrides"]},
            {"admin_overrides": {**(current["admin_overrides"] or {}), **changes},
             "admin_override_status": "needs_review"},
        )
    return {"id": place_id, "admin_override_status": "needs_review"}


@router.post("/places/{place_id}/overrides/verify")
def verify_place_override(
    place_id: int, request: Request, connection: Connection = Depends(get_db),
    user: dict = Depends(require_roles(*ADMIN_ROLES)),
):
    with connection.transaction():
        row = connection.execute(
            "select admin_overrides, admin_override_status from app.places where id=%s for update",
            (place_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy địa điểm.")
        if not row["admin_overrides"]:
            raise HTTPException(status_code=409, detail="Không có nội dung hiệu chỉnh để xác minh.")
        evidence = connection.execute(
            "select count(*) as total, "
            "count(*) filter (where verification_status='verified' and coalesce(trim(quote_text),'')!='') as verified "
            "from app.place_sources where place_id=%s",
            (place_id,),
        ).fetchone()
        if evidence["total"] == 0 or evidence["total"] != evidence["verified"]:
            raise HTTPException(status_code=422, detail="Cần ít nhất một nguồn đã xác minh cho hiệu chỉnh.")
        connection.execute(
            "update app.places set admin_override_status='verified' where id=%s",
            (place_id,),
        )
        _audit(
            connection, request, user, "verify_override", "place", str(place_id),
            {"admin_override_status": row["admin_override_status"]},
            {"admin_override_status": "verified"},
        )
    return {"id": place_id, "admin_override_status": "verified"}


@router.delete("/places/{place_id}", status_code=204)
def archive_place(
    place_id: int, request: Request, connection: Connection = Depends(get_db),
    user: dict = Depends(require_roles(*ADMIN_ROLES)),
):
    with connection.transaction():
        row = connection.execute(
            "select admin_archived_at from app.places where id=%s for update",
            (place_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy địa điểm.")
        connection.execute(
            "update app.places set admin_archived_at=coalesce(admin_archived_at,now()) where id=%s",
            (place_id,),
        )
        _audit(connection, request, user, "archive", "place", str(place_id),
               {"admin_archived_at": row["admin_archived_at"]}, {"admin_archived_at": "archived"})
    return Response(status_code=204)


@router.post("/places/{place_id}/sources", status_code=201)
def add_place_sources(
    place_id: int, payload: EntitySourcesWrite, request: Request,
    connection: Connection = Depends(get_db),
    user: dict = Depends(require_roles(*WRITE_ROLES)),
):
    pages = _validated_source_pages(connection, payload.citations)
    with connection.transaction():
        place = connection.execute(
            "select id,source_name from app.places where id=%s and admin_archived_at is null for update",
            (place_id,),
        ).fetchone()
        if place is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy địa điểm.")
        for citation in payload.citations:
            connection.execute(
                """
                insert into app.place_sources
                  (place_id,source_id,printed_page,file_page,quote_text,verification_status)
                values (%s,%s,%s,%s,%s,'needs_review')
                on conflict (place_id,source_id,file_page) do update set
                  printed_page=excluded.printed_page, quote_text=excluded.quote_text,
                  verification_status='needs_review'
                """,
                (
                    place_id, citation.source_id,
                    pages[(citation.source_id, citation.file_page)],
                    citation.file_page, citation.quote_text.strip(),
                ),
            )
        _audit(
            connection, request, user, "add_sources", "place", str(place_id), None,
            {"citations": [item.model_dump() for item in payload.citations]},
        )
    return {"place_id": place_id, "citations_added": len(payload.citations), "needs_review": True}


@router.post("/places/{place_id}/verify")
def verify_place(
    place_id: int, request: Request, connection: Connection = Depends(get_db),
    user: dict = Depends(require_roles(*ADMIN_ROLES)),
):
    with connection.transaction():
        place = connection.execute(
            "select id,source_name,verification_status from app.places "
            "where id=%s and admin_archived_at is null for update",
            (place_id,),
        ).fetchone()
        if place is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy địa điểm.")
        evidence = connection.execute(
            "select count(*) as total, count(*) filter (where coalesce(trim(quote_text),'')!='') as quoted "
            "from app.place_sources where place_id=%s",
            (place_id,),
        ).fetchone()
        if evidence["total"] == 0 or evidence["total"] != evidence["quoted"]:
            raise HTTPException(status_code=422, detail="Cần citation có quote trước khi xác minh.")
        connection.execute(
            "update app.place_sources set verification_status='verified' where place_id=%s",
            (place_id,),
        )
        connection.execute(
            "update app.places set verification_status='verified' where id=%s",
            (place_id,),
        )
        _audit(
            connection, request, user, "verify", "place", str(place_id),
            {"verification_status": place["verification_status"]},
            {"verification_status": "verified"},
        )
    return {"id": place_id, "verification_status": "verified"}


@router.get("/sources", dependencies=[Depends(require_roles(*READ_ROLES))])
def admin_sources(
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
    connection: Connection = Depends(get_db),
):
    total = connection.execute("select count(*) as total from app.sources").fetchone()["total"]
    items = connection.execute(
        "select id,title,authors,publisher,published_year,source_type,reliability_tier,"
        "processing_status from app.sources order by title limit %s offset %s",
        (page_size, (page - 1) * page_size),
    ).fetchall()
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/sources/{source_id}/pages/{file_page}", dependencies=[Depends(require_roles(*READ_ROLES))])
def admin_source_page(
    source_id: int,
    file_page: int,
    connection: Connection = Depends(get_db),
):
    page = connection.execute(
        """
        select d.file_name, p.file_page, p.printed_page, p.printed_page_label,
               p.body, p.footnotes, p.tables_json
        from raw.pdf_documents d
        join raw.document_pages p on p.document_id=d.id
        where d.source_id=%s and p.file_page=%s
        """,
        (source_id, file_page),
    ).fetchone()
    if page is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy trang nguồn.")
    return page


@router.get("/etl/runs", dependencies=[Depends(require_roles(*READ_ROLES))])
def etl_runs(
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
    connection: Connection = Depends(get_db),
):
    total = connection.execute("select count(*) as total from raw.etl_runs").fetchone()["total"]
    items = connection.execute(
        "select id,started_at,finished_at,status,total_files,processed_files,skipped_files,"
        "failed_files,records_extracted,records_loaded,records_skipped,error_summary "
        "from raw.etl_runs order by started_at desc limit %s offset %s",
        (page_size, (page - 1) * page_size),
    ).fetchall()
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/etl/logs", dependencies=[Depends(require_roles(*READ_ROLES))])
def etl_logs(
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
    connection: Connection = Depends(get_db),
):
    total = connection.execute("select count(*) as total from raw.etl_file_logs").fetchone()["total"]
    items = connection.execute(
        "select id,run_id,file_name,file_hash,adapter_name,status,started_at,finished_at,"
        "pages_total,pages_extracted,tables_extracted,records_extracted,records_loaded,"
        "records_skipped,error_stage,error_message "
        "from raw.etl_file_logs order by started_at desc limit %s offset %s",
        (page_size, (page - 1) * page_size),
    ).fetchall()
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/users")
def admin_users(
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
    connection: Connection = Depends(get_db),
    user: dict = Depends(require_roles(*SUPER_ADMIN_ROLE)),
):
    with connection.transaction():
        _lock_super_admin_user_management(connection, user)
        total = connection.execute("select count(*) as total from app.admin_users").fetchone()["total"]
        items = connection.execute(
            "select id,username,display_name,email,role,is_active,created_at,updated_at,last_login_at "
            "from app.admin_users order by username limit %s offset %s",
            (page_size, (page - 1) * page_size),
        ).fetchall()
    return {"items": items, "total": total, "page": page, "page_size": page_size}


def _lock_super_admin_user_management(connection: Connection, user: dict) -> None:
    connection.execute(
        "select pg_advisory_xact_lock(hashtextextended('suviet:admin-user-management', 0))"
    )
    actor = connection.execute(
        "select role,is_active from app.admin_users where id=%s for update",
        (user["id"],),
    ).fetchone()
    if actor is None or not actor["is_active"] or actor["role"] != "super_admin":
        raise HTTPException(status_code=403, detail="Chỉ super_admin đang hoạt động được phép quản lý tài khoản.")


@router.post("/users", status_code=201)
def create_admin_user(
    payload: UserCreate, request: Request, connection: Connection = Depends(get_db),
    user: dict = Depends(require_roles(*SUPER_ADMIN_ROLE)),
):
    with connection.transaction():
        _lock_super_admin_user_management(connection, user)
        existing = connection.execute(
            "select id from app.admin_users where lower(username)=lower(%s) "
            "or lower(email)=lower(coalesce(%s::text,'')) limit 1",
            (payload.username, payload.email),
        ).fetchone()
        if existing is not None:
            raise HTTPException(status_code=409, detail="Tên đăng nhập hoặc email đã tồn tại.")
        created = connection.execute(
            "insert into app.admin_users(username,display_name,email,password_hash,role) "
            "values (%s,%s,%s,%s,%s) returning id,username,display_name,email,role,is_active",
            (
                payload.username,
                payload.display_name,
                payload.email,
                hash_password(payload.password),
                payload.role,
            ),
        ).fetchone()
        _audit(connection, request, user, "create", "admin_user", str(created["id"]), None, created)
    return created


@router.patch("/users/{user_id}")
def update_admin_user(
    user_id: int, payload: UserUpdate, request: Request,
    connection: Connection = Depends(get_db),
    user: dict = Depends(require_roles(*SUPER_ADMIN_ROLE)),
):
    changes = payload.model_dump(exclude_unset=True)
    allowed = {"display_name", "email", "role", "is_active"}
    if not changes.keys() <= allowed:
        raise HTTPException(status_code=422, detail="Có trường không được phép cập nhật.")
    assignments = ", ".join(f"{column}=%s" for column in changes)
    with connection.transaction():
        _lock_super_admin_user_management(connection, user)
        before = connection.execute(
            "select id,username,display_name,email,role,is_active "
            "from app.admin_users where id=%s for update",
            (user_id,),
        ).fetchone()
        if before is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản.")
        if user_id == user["id"] and changes.get("is_active") is False:
            raise HTTPException(status_code=409, detail="Không thể khóa chính tài khoản đang đăng nhập.")
        if user_id == user["id"] and "role" in changes:
            raise HTTPException(status_code=409, detail="Không thể tự đổi vai trò tài khoản đang đăng nhập.")
        loses_super_admin = (
            before["role"] == "super_admin"
            and before["is_active"]
            and (
                changes.get("role", before["role"]) != "super_admin"
                or changes.get("is_active", before["is_active"]) is False
            )
        )
        if loses_super_admin:
            remaining = connection.execute(
                "select count(*) as total from app.admin_users "
                "where role='super_admin' and is_active and id<>%s",
                (user_id,),
            ).fetchone()["total"]
            if remaining == 0:
                raise HTTPException(
                    status_code=409,
                    detail="Không thể hạ quyền hoặc khóa super_admin cuối cùng.",
                )
        after = connection.execute(
            f"update app.admin_users set {assignments}, updated_at=now() where id=%s "
            "returning id,username,display_name,email,role,is_active",
            [*changes.values(), user_id],
        ).fetchone()
        role_changed = before["role"] != after["role"]
        status_changed = before["is_active"] != after["is_active"]
        if role_changed or status_changed:
            connection.execute(
                "update app.admin_refresh_tokens set revoked_at=coalesce(revoked_at,now()) "
                "where user_id=%s and revoked_at is null",
                (user_id,),
            )
        action = "role_change" if role_changed else "account_status_change" if status_changed else "update"
        _audit(connection, request, user, action, "admin_user", str(user_id), before, after)
    return after


@router.post("/users/{user_id}/password")
def reset_admin_user_password(
    user_id: int,
    payload: AdminPasswordUpdate,
    request: Request,
    connection: Connection = Depends(get_db),
    user: dict = Depends(require_roles(*SUPER_ADMIN_ROLE)),
):
    with connection.transaction():
        _lock_super_admin_user_management(connection, user)
        target = connection.execute(
            "select id,username from app.admin_users where id=%s for update",
            (user_id,),
        ).fetchone()
        if target is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản.")
        connection.execute(
            "update app.admin_users set password_hash=%s,updated_at=now() where id=%s",
            (hash_password(payload.password), user_id),
        )
        revoked = connection.execute(
            "update app.admin_refresh_tokens set revoked_at=coalesce(revoked_at,now()) "
            "where user_id=%s and revoked_at is null",
            (user_id,),
        ).rowcount
        _audit(
            connection,
            request,
            user,
            "password_reset",
            "admin_user",
            str(user_id),
            None,
            {"username": target["username"], "password_updated": True, "sessions_revoked": revoked},
        )
    return {"id": user_id, "password_updated": True, "sessions_revoked": revoked}


@router.get("/content-drafts", dependencies=[Depends(require_roles(*READ_ROLES))])
def content_drafts(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    workflow_state: str | None = None,
    connection: Connection = Depends(get_db),
):
    states = {"Draft", "Submitted", "In review", "Approved", "Rejected", "Published", "Archived"}
    if workflow_state is not None and workflow_state not in states:
        raise HTTPException(status_code=422, detail="Trạng thái workflow không hợp lệ.")
    filters = ["true"]
    params: list = []
    if workflow_state is not None:
        filters.append("workflow_state=%s")
        params.append(workflow_state)
    where = " and ".join(filters)
    total = connection.execute(
        f"select count(*) as total from app.content_drafts where {where}",
        params,
    ).fetchone()["total"]
    items = connection.execute(
        "select id,target_type,target_key,source_chapter,status,workflow_state,"
        "submitted_by,reviewer_id,created_at,submitted_at,reviewed_at,published_at "
        f"from app.content_drafts where {where} order by created_at desc,id desc "
        "limit %s offset %s",
        [*params, page_size, (page - 1) * page_size],
    ).fetchall()
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/content-drafts/{draft_id}", dependencies=[Depends(require_roles(*READ_ROLES))])
def content_draft_detail(draft_id: int, connection: Connection = Depends(get_db)):
    draft = connection.execute(
        "select id,target_type,target_key,source_chapter,status,workflow_state,content_json,"
        "submitted_by,reviewer_id,created_at,submitted_at,reviewed_at,published_at "
        "from app.content_drafts where id=%s",
        (draft_id,),
    ).fetchone()
    if draft is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy bản nháp.")
    claims, _ = _draft_claims_with_evidence(connection, draft_id)
    return {**draft, "claims": claims}


@router.get("/content-drafts/{draft_id}/history", dependencies=[Depends(require_roles(*READ_ROLES))])
def content_draft_history(draft_id: int, connection: Connection = Depends(get_db)):
    exists = connection.execute(
        "select 1 from app.content_drafts where id=%s",
        (draft_id,),
    ).fetchone()
    if exists is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy bản nháp.")
    return connection.execute(
        "select h.id,h.actor_id,u.username,h.from_state,h.to_state,h.note,h.created_at "
        "from app.content_draft_workflow_history h "
        "left join app.admin_users u on u.id=h.actor_id "
        "where h.draft_id=%s order by h.created_at,h.id",
        (draft_id,),
    ).fetchall()


@router.post("/content-drafts/{draft_id}/transitions")
def transition_content_draft(
    draft_id: int,
    payload: ContentDraftTransition,
    request: Request,
    connection: Connection = Depends(get_db),
    user: dict = Depends(require_roles(*WRITE_ROLES)),
):
    with connection.transaction():
        draft = connection.execute(
            "select id,target_type,target_key,status,workflow_state,submitted_by,reviewer_id "
            "from app.content_drafts where id=%s for update",
            (draft_id,),
        ).fetchone()
        if draft is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy bản nháp.")
        errors = validate_draft_workflow_transition(
            draft["workflow_state"],
            payload.target_state,
            user["role"],
            actor_id=user["id"],
            submitted_by=draft["submitted_by"],
            note=payload.note,
        )
        if errors:
            raise HTTPException(status_code=409, detail=" ".join(errors))
        if payload.target_state in {"Approved", "Published"}:
            _, evidence_errors = _draft_claims_with_evidence(connection, draft_id)
            if evidence_errors:
                raise HTTPException(status_code=422, detail=" ".join(evidence_errors))

        legacy_status = {
            "Draft": "needs_review",
            "Submitted": "needs_review",
            "In review": "needs_review",
            "Approved": "verified",
            "Rejected": "rejected",
            "Published": "verified",
            "Archived": "verified",
        }[payload.target_state]
        connection.execute(
            """
            update app.content_drafts
            set workflow_state=%s,status=%s,
              submitted_by=case when %s='Submitted' then %s
                                when %s='Draft' then null else submitted_by end,
              reviewer_id=case when %s='In review' then %s
                               when %s='Draft' then null else reviewer_id end,
              submitted_at=case when %s='Submitted' then now()
                                when %s='Draft' then null else submitted_at end,
              reviewed_at=case when %s in ('Approved','Rejected') then now()
                               when %s='Draft' then null else reviewed_at end,
              published_at=case when %s='Published' then now()
                                when %s='Draft' then null else published_at end
            where id=%s
            """,
            (
                payload.target_state,
                legacy_status,
                payload.target_state, user["id"], payload.target_state,
                payload.target_state, user["id"], payload.target_state,
                payload.target_state, payload.target_state,
                payload.target_state, payload.target_state,
                payload.target_state, payload.target_state,
                draft_id,
            ),
        )
        connection.execute(
            "insert into app.content_draft_workflow_history"
            "(draft_id,actor_id,from_state,to_state,note) values (%s,%s,%s,%s,%s)",
            (draft_id, user["id"], draft["workflow_state"], payload.target_state, payload.note),
        )
        _audit(
            connection,
            request,
            user,
            "workflow_transition",
            "content_draft",
            str(draft_id),
            {"workflow_state": draft["workflow_state"], "status": draft["status"]},
            {"workflow_state": payload.target_state, "status": legacy_status, "note": payload.note},
        )
    return {"id": draft_id, "workflow_state": payload.target_state, "status": legacy_status}


@router.get("/audit-logs", dependencies=[Depends(require_roles(*ADMIN_ROLES))])
def audit_logs(
    page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=100),
    connection: Connection = Depends(get_db),
):
    total = connection.execute("select count(*) as total from app.admin_audit_logs").fetchone()["total"]
    items = connection.execute(
        "select l.id,l.actor_id,u.username,l.action,l.entity_type,l.entity_key,"
        "l.before_data,l.after_data,l.remote_addr,l.user_agent,l.created_at "
        "from app.admin_audit_logs l left join app.admin_users u on u.id=l.actor_id "
        "order by l.created_at desc limit %s offset %s",
        (page_size, (page - 1) * page_size),
    ).fetchall()
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/quizzes", dependencies=[Depends(require_roles(*READ_ROLES))])
def admin_quizzes(
    connection: Connection = Depends(get_db),
):
    return connection.execute(
        "select id,code,title,description,difficulty,topic,status,created_at "
        "from app.quizzes order by title"
    ).fetchall()


@router.post("/quizzes")
def create_quiz(
    payload: QuizCreateAdmin,
    request: Request,
    connection: Connection = Depends(get_db),
    user: dict = Depends(require_roles(*ADMIN_ROLES)),
):
    with connection.transaction():
        existing = connection.execute(
            "select id from app.quizzes where code=%s",
            (payload.code,),
        ).fetchone()
        if existing is not None:
            raise HTTPException(status_code=409, detail="Quiz code đã tồn tại.")
        quiz = connection.execute(
            "insert into app.quizzes(code,title,description,difficulty,topic,status) "
            "values (%s,%s,%s,%s,%s,'draft') returning id,code,title,status",
            (payload.code, payload.title, payload.description, payload.difficulty, payload.topic),
        ).fetchone()
        version = connection.execute(
            "insert into app.quiz_versions(quiz_id,version_no,title,status) "
            "values (%s,1,%s,'draft') returning id",
            (quiz["id"], payload.title),
        ).fetchone()
        _audit(connection, request, user, "create", "quiz", str(quiz["id"]), None, quiz)
    return {**quiz, "version_id": version["id"]}


@router.post("/quizzes/{quiz_id}/versions/{version_id}/questions")
def create_quiz_question(
    quiz_id: int,
    version_id: int,
    payload: QuizQuestionCreate,
    request: Request,
    connection: Connection = Depends(get_db),
    user: dict = Depends(require_roles(*ADMIN_ROLES)),
):
    with connection.transaction():
        version = connection.execute(
            "select id from app.quiz_versions where id=%s and quiz_id=%s for update",
            (version_id, quiz_id),
        ).fetchone()
        if version is None:
            raise HTTPException(status_code=404, detail="Quiz version không tồn tại.")
        question = connection.execute(
            "insert into app.quiz_questions(quiz_id) values (%s) returning id",
            (quiz_id,),
        ).fetchone()
        question_version = connection.execute(
            "insert into app.quiz_question_versions"
            "(question_id,version_no,prompt,explanation,difficulty,topic,status) "
            "values (%s,1,%s,%s,%s,%s,'draft') returning id",
            (
                question["id"],
                payload.prompt,
                payload.explanation,
                payload.difficulty,
                payload.topic,
            ),
        ).fetchone()
        for sort_order, option in enumerate(payload.options):
            connection.execute(
                "insert into app.quiz_options(question_version_id,text,is_correct,sort_order) "
                "values (%s,%s,%s,%s)",
                (
                    question_version["id"],
                    option.text,
                    option.is_correct,
                    sort_order,
                ),
            )
        sort_order = connection.execute(
            "select coalesce(max(sort_order),0)+1 as next from app.quiz_version_questions "
            "where quiz_version_id=%s",
            (version_id,),
        ).fetchone()["next"]
        connection.execute(
            "insert into app.quiz_version_questions(quiz_version_id,question_version_id,sort_order) "
            "values (%s,%s,%s)",
            (version_id, question_version["id"], sort_order),
        )
        _audit(
            connection,
            request,
            user,
            "create",
            "quiz_question",
            str(question["id"]),
            None,
            {"question_version_id": question_version["id"]},
        )
    return {"quiz_id": quiz_id, "question_id": question["id"], "question_version_id": question_version["id"]}


@router.post("/quizzes/{quiz_id}/versions/{version_id}/publish")
def publish_quiz(
    quiz_id: int,
    version_id: int,
    request: Request,
    connection: Connection = Depends(get_db),
    user: dict = Depends(require_roles(*ADMIN_ROLES)),
):
    with connection.transaction():
        version = connection.execute(
            "select id from app.quiz_versions where id=%s and quiz_id=%s for update",
            (version_id, quiz_id),
        ).fetchone()
        if version is None:
            raise HTTPException(status_code=404, detail="Quiz version không tồn tại.")
        question_count = connection.execute(
            "select count(*) as total from app.quiz_version_questions where quiz_version_id=%s",
            (version_id,),
        ).fetchone()["total"]
        if question_count == 0:
            raise HTTPException(status_code=409, detail="Quiz chưa có câu hỏi.")
        invalid = connection.execute(
            "select count(*) as total "
            "from app.quiz_version_questions zvq "
            "join app.quiz_question_versions qv on qv.id=zvq.question_version_id "
            "where zvq.quiz_version_id=%s "
            "and ((select count(*) from app.quiz_options o where o.question_version_id=qv.id)=0 "
            "or not exists(select 1 from app.quiz_options o where o.question_version_id=qv.id and o.is_correct))",
            (version_id,),
        ).fetchone()["total"]
        if invalid:
            raise HTTPException(status_code=409, detail="Có câu hỏi thiếu option hoặc đáp án đúng.")
        connection.execute(
            "update app.quiz_question_versions set status='published' "
            "where id in (select question_version_id from app.quiz_version_questions where quiz_version_id=%s)",
            (version_id,),
        )
        connection.execute(
            "update app.quiz_versions set status='published' where id=%s",
            (version_id,),
        )
        connection.execute(
            "update app.quizzes set status='published' where id=%s",
            (quiz_id,),
        )
        _audit(connection, request, user, "publish", "quiz", str(quiz_id), None, {"version_id": version_id})
    return {"quiz_id": quiz_id, "version_id": version_id, "status": "published"}


@router.post("/quizzes/{quiz_id}/versions/{version_id}/questions/{question_id}/versions")
def create_quiz_question_version(
    quiz_id: int,
    version_id: int,
    question_id: int,
    payload: QuizQuestionCreate,
    request: Request,
    connection: Connection = Depends(get_db),
    user: dict = Depends(require_roles(*ADMIN_ROLES)),
):
    with connection.transaction():
        question = connection.execute(
            "select id from app.quiz_questions where id=%s and quiz_id=%s",
            (question_id, quiz_id),
        ).fetchone()
        if question is None:
            raise HTTPException(status_code=404, detail="Câu hỏi không tồn tại.")
        version_no = connection.execute(
            "select coalesce(max(version_no),0)+1 as next "
            "from app.quiz_question_versions where question_id=%s",
            (question_id,),
        ).fetchone()["next"]
        question_version = connection.execute(
            "insert into app.quiz_question_versions"
            "(question_id,version_no,prompt,explanation,difficulty,topic,status) "
            "values (%s,%s,%s,%s,%s,%s,'draft') returning id",
            (
                question_id,
                version_no,
                payload.prompt,
                payload.explanation,
                payload.difficulty,
                payload.topic,
            ),
        ).fetchone()
        for sort_order, option in enumerate(payload.options):
            connection.execute(
                "insert into app.quiz_options(question_version_id,text,is_correct,sort_order) "
                "values (%s,%s,%s,%s)",
                (question_version["id"], option.text, option.is_correct, sort_order),
            )
        connection.execute(
            "update app.quiz_version_questions set question_version_id=%s "
            "where quiz_version_id=%s and question_version_id in "
            "(select id from app.quiz_question_versions where question_id=%s)",
            (question_version["id"], version_id, question_id),
        )
        _audit(
            connection,
            request,
            user,
            "question_version",
            "quiz_question",
            str(question_id),
            None,
            {"question_version_id": question_version["id"]},
        )
    return {"question_id": question_id, "question_version_id": question_version["id"], "version_no": version_no}
