"""Public, verified-only read API for the executable app/raw schema."""

from typing import Any, Literal
from datetime import UTC, datetime, timedelta
import hashlib
import secrets

from fastapi import APIRouter, Depends, HTTPException, Query
from psycopg import Connection

from app.db import get_db
from app.schemas import (
    EventRelationPublic,
    PageResult,
    PublicEventDetail,
    PublicEventSummary,
    QuizDetail,
    QuizSubmitRequest,
    QuizSubmitResult,
    QuizSummary,
    QuizAttemptSubmitRequest,
    QuizAttemptStartResult,
    QuizAttemptResultRequest,
)

router = APIRouter(tags=["public"])

CURRENT_VERSIONS = """
with current_versions as (
    select distinct on (v.event_id) v.*
    from app.event_versions v
    where v.status = 'published'
      and v.verification_status = 'verified'
      and not v.has_conflict
    order by v.event_id, v.version_no desc, v.id desc
)
"""


def _page_result(
    connection: Connection,
    select_sql: str,
    count_sql: str,
    params: list[Any],
    page: int,
    page_size: int,
) -> dict[str, Any]:
    total = connection.execute(count_sql, params).fetchone()["total"]
    items = connection.execute(
        select_sql,
        [*params, page_size, (page - 1) * page_size],
    ).fetchall()
    return {"items": items, "total": total, "page": page, "page_size": page_size}


def _apply_overrides(row: dict[str, Any], allowed_fields: set[str]) -> dict[str, Any]:
    result = dict(row)
    overrides = result.pop("admin_overrides", None)
    status = result.pop("admin_override_status", None)
    result.pop("verification_status", None)
    if status == "verified" and isinstance(overrides, dict):
        result.update({key: value for key, value in overrides.items() if key in allowed_fields})
    return result


def _append_event_filters(
    filters: list[str],
    params: list[Any],
    q: str | None,
    year_from: int | None,
    year_to: int | None,
    place_id: int | None,
    figure_id: int | None,
    event_type: str | None = None,
) -> None:
    if q:
        filters.append(
            "(v.title ilike %s or coalesce(v.summary, '') ilike %s "
            "or coalesce(v.location_text, '') ilike %s or e.code ilike %s)"
        )
        pattern = f"%{q.strip()}%"
        params.extend([pattern] * 4)
    if year_from is not None:
        filters.append("v.start_year >= %s")
        params.append(year_from)
    if year_to is not None:
        filters.append("v.start_year <= %s")
        params.append(year_to)
    if place_id is not None:
        filters.append(
            "exists (select 1 from app.event_version_places vp "
            "where vp.event_version_id = v.id and vp.place_id = %s)"
        )
        params.append(place_id)
    if figure_id is not None:
        filters.append(
            "exists (select 1 from app.event_version_figures vf "
            "where vf.event_version_id = v.id and vf.figure_id = %s)"
        )
        params.append(figure_id)
    if event_type:
        filters.append("v.event_type=%s")
        params.append(event_type.strip())


def _event_list_query(
    connection: Connection,
    *,
    q: str | None,
    year_from: int | None,
    year_to: int | None,
    place_id: int | None,
    figure_id: int | None,
    event_type: str | None,
    status: Literal["published"],
    sort: str,
    page: int,
    page_size: int,
) -> dict[str, Any]:
    filters = ["e.admin_archived_at is null"]
    params: list[Any] = []
    _append_event_filters(
        filters,
        params,
        q,
        year_from,
        year_to,
        place_id,
        figure_id,
        event_type,
    )
    where = " and ".join(filters)
    order = {
        "newest": "v.start_year desc nulls last, e.code",
        "oldest": "v.start_year asc nulls last, e.code",
        "title": "v.title asc, e.code",
    }[sort]
    select_sql = CURRENT_VERSIONS + f"""
        select e.code, v.title, v.summary, v.start_year, v.end_year, v.date_text,
               v.date_certainty, v.event_type, v.location_text,
               coalesce((
                   select json_agg(json_build_object('id', f.id, 'name', f.name) order by f.name)
                   from app.event_version_figures vf
                   join app.figures f on f.id = vf.figure_id
                   where vf.event_version_id = v.id and f.verification_status = 'verified'
               ), '[]'::json) as figures,
               coalesce((
                   select json_agg(json_build_object('id', p.id, 'name', p.source_name) order by p.source_name)
                   from app.event_version_places vp
                   join app.places p on p.id = vp.place_id
                   where vp.event_version_id = v.id
                     and p.verification_status = 'verified'
                     and p.admin_archived_at is null
               ), '[]'::json) as places
        from app.events e
        join current_versions v on v.event_id = e.id
        where {where}
        order by {order}
        limit %s offset %s
    """
    count_sql = CURRENT_VERSIONS + f"""
        select count(*) as total
        from app.events e
        join current_versions v on v.event_id = e.id
        where {where}
    """
    return _page_result(connection, select_sql, count_sql, params, page, page_size)


@router.get("/dashboard/stats")
def dashboard_stats(connection: Connection = Depends(get_db)):
    return connection.execute(
        CURRENT_VERSIONS
        + """
        select
          (select count(*) from app.events e join current_versions v on v.event_id=e.id
             where e.admin_archived_at is null) as events,
          (select count(*) from app.figures where verification_status='verified'
             and admin_archived_at is null) as figures,
          (select count(*) from app.places where verification_status='verified'
             and admin_archived_at is null) as places,
          (select count(*) from app.sources) as sources
        """
    ).fetchone()


@router.get("/events", response_model=PageResult[PublicEventSummary])
def list_events(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    q: str | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
    place_id: int | None = None,
    figure_id: int | None = None,
    event_type: str | None = None,
    status: Literal["published"] = "published",
    sort: str = Query("newest", pattern="^(newest|oldest|title)$"),
    connection: Connection = Depends(get_db),
):
    if year_from is not None and year_to is not None and year_from > year_to:
        raise HTTPException(status_code=422, detail="year_from phải nhỏ hơn hoặc bằng year_to.")
    return _event_list_query(
        connection,
        q=q,
        year_from=year_from,
        year_to=year_to,
        place_id=place_id,
        figure_id=figure_id,
        event_type=event_type,
        status=status,
        sort=sort,
        page=page,
        page_size=page_size,
    )


@router.get("/events/{code}", response_model=PublicEventDetail)
def get_event(code: str, connection: Connection = Depends(get_db)):
    event = connection.execute(
        CURRENT_VERSIONS
        + """
        select e.code, v.title, v.summary, v.content, v.start_year, v.start_month,
               v.start_day, v.end_year, v.end_month, v.end_day, v.date_text,
               v.date_certainty, v.event_type, v.location_text, v.context,
               v.root_cause, v.direct_cause, v.objectives, v.forces, v.direct_result,
               v.long_term_impact, v.historical_significance, v.historical_lessons,
               v.period_text
        from app.events e join current_versions v on v.event_id=e.id
        where e.code=%s and e.admin_archived_at is null
        """,
        (code,),
    ).fetchone()
    if event is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy sự kiện đã xác minh.")

    version_id = connection.execute(
        CURRENT_VERSIONS
        + "select v.id from app.events e join current_versions v on v.event_id=e.id where e.code=%s",
        (code,),
    ).fetchone()["id"]
    figures = connection.execute(
        "select f.id, f.name, vf.role_note from app.event_version_figures vf "
        "join app.figures f on f.id=vf.figure_id "
        "where vf.event_version_id=%s and f.verification_status='verified' "
        "and f.admin_archived_at is null order by f.name",
        (version_id,),
    ).fetchall()
    places = connection.execute(
        "select p.id, p.source_name as name, p.latitude, p.longitude, vp.name_in_source "
        "from app.event_version_places vp join app.places p on p.id=vp.place_id "
        "where vp.event_version_id=%s and p.verification_status='verified' "
        "and p.admin_archived_at is null order by p.source_name",
        (version_id,),
    ).fetchall()
    sources = connection.execute(
        "select s.id, s.title, s.authors, s.publisher, s.published_year, "
        "evs.printed_page, evs.file_page "
        "from app.event_version_sources evs join app.sources s on s.id=evs.source_id "
        "where evs.event_version_id=%s and evs.verified order by s.title, evs.file_page",
        (version_id,),
    ).fetchall()
    dynasties = connection.execute(
        "select d.id, d.name from app.event_version_dynasties vd "
        "join app.dynasties d on d.id=vd.dynasty_id "
        "where vd.event_version_id=%s and d.verification_status='verified' order by d.name",
        (version_id,),
    ).fetchall()
    timelines = connection.execute(
        "select sequence_no, time_text, start_year, start_month, start_day, end_year, "
        "location, details, normalized_summary, participants, participant_roles, "
        "key_actions, forces, stage_result, printed_page, file_page "
        "from app.event_timelines where event_version_id=%s "
        "and verification_status='verified' order by sequence_no",
        (version_id,),
    ).fetchall()
    return {
        **event, "figures": figures, "places": places, "dynasties": dynasties,
        "sources": sources, "timeline": timelines,
    }


@router.get("/figures")
def list_figures(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    q: str | None = None,
    connection: Connection = Depends(get_db),
):
    filters = ["f.verification_status='verified'", "f.admin_archived_at is null"]
    params: list[Any] = []
    if q:
        filters.append(
            "(f.name ilike %s or coalesce(f.description,'') ilike %s "
            "or coalesce(f.biography,'') ilike %s)"
        )
        params.extend([f"%{q.strip()}%"] * 3)
    where = " and ".join(filters)
    select_sql = f"""
        select f.id, f.name, f.description, f.birth_name, f.courtesy_name, f.aliases,
          f.birth_year, f.death_year, f.hometown, f.origin, f.family_background,
          f.biography, f.titles_positions, f.dynasty_or_period, f.historical_role,
          f.contributions, f.admin_overrides, f.admin_override_status, f.verification_status
        from app.figures f where {where}
        order by f.name limit %s offset %s
    """
    count_sql = f"select count(*) as total from app.figures f where {where}"
    result = _page_result(connection, select_sql, count_sql, params, page, page_size)
    allowed = {
        "description", "birth_name", "courtesy_name", "aliases", "birth_year", "death_year",
        "hometown", "origin", "family_background", "biography", "titles_positions",
        "dynasty_or_period", "historical_role", "contributions",
    }
    result["items"] = [_apply_overrides(row, allowed) for row in result["items"]]
    return result


@router.get("/figures/{figure_id}")
def get_figure(figure_id: int, connection: Connection = Depends(get_db)):
    figure = connection.execute(
        """
        select f.id, f.name, f.description, f.birth_name, f.courtesy_name, f.aliases,
          f.birth_year, f.death_year, f.hometown, f.origin, f.family_background,
          f.biography, f.titles_positions, f.dynasty_or_period, f.historical_role,
          f.contributions, f.admin_overrides, f.admin_override_status, f.verification_status
        from app.figures f
        where f.id=%s and f.verification_status='verified' and f.admin_archived_at is null
        """,
        (figure_id,),
    ).fetchone()
    if figure is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhân vật đã xác minh.")
    figure = _apply_overrides(
        figure,
        {
            "description", "birth_name", "courtesy_name", "aliases", "birth_year", "death_year",
            "hometown", "origin", "family_background", "biography", "titles_positions",
            "dynasty_or_period", "historical_role", "contributions",
        },
    )
    events = connection.execute(
        CURRENT_VERSIONS
        + """
        select e.code, v.title, v.start_year, v.end_year
        from app.event_version_figures vf
        join current_versions v on v.id=vf.event_version_id
        join app.events e on e.id=v.event_id
        where vf.figure_id=%s and e.admin_archived_at is null
        order by v.start_year nulls last, e.code
        """,
        (figure_id,),
    ).fetchall()
    sources = connection.execute(
        "select s.id, s.title, s.authors, s.publisher, s.published_year, fs.printed_page, fs.file_page "
        "from app.figure_sources fs join app.sources s on s.id=fs.source_id "
        "where fs.figure_id=%s and fs.verification_status='verified' "
        "order by s.title, fs.file_page",
        (figure_id,),
    ).fetchall()
    places = connection.execute(
        CURRENT_VERSIONS
        + """
        select distinct p.id, p.source_name, p.latitude, p.longitude
        from app.event_version_figures vf
        join current_versions v on v.id=vf.event_version_id
        join app.events e on e.id=v.event_id
        join app.event_version_places vp on vp.event_version_id=v.id
        join app.places p on p.id=vp.place_id
        where vf.figure_id=%s and p.verification_status='verified'
          and p.admin_archived_at is null and e.admin_archived_at is null
        order by p.source_name
        """,
        (figure_id,),
    ).fetchall()
    return {**figure, "events": events, "places": places, "sources": sources}


@router.get("/places")
def list_places(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    q: str | None = None,
    connection: Connection = Depends(get_db),
):
    filters = ["p.verification_status='verified'", "p.admin_archived_at is null"]
    params: list[Any] = []
    if q:
        filters.append(
            "(p.source_name ilike %s or coalesce(p.location_note,'') ilike %s "
            "or exists (select 1 from app.place_names n where n.place_id=p.id and n.name ilike %s))"
        )
        params.extend([f"%{q.strip()}%"] * 3)
    where = " and ".join(filters)
    select_sql = f"""
        select p.id, p.source_name, p.latitude, p.longitude, p.location_note, p.region,
          p.historical_description, p.admin_overrides, p.admin_override_status,
          p.verification_status,
          (select count(distinct v.id) from app.event_version_places vp
             join app.event_versions v on v.id=vp.event_version_id
           join app.events e on e.id=v.event_id
             where vp.place_id=p.id and v.status='published'
             and v.verification_status='verified' and not v.has_conflict
             and e.admin_archived_at is null) as event_count
        from app.places p where {where}
        order by source_name limit %s offset %s
    """
    count_sql = f"select count(*) as total from app.places p where {where}"
    result = _page_result(connection, select_sql, count_sql, params, page, page_size)
    result["items"] = [
        _apply_overrides(
            row,
            {"source_name", "latitude", "longitude", "location_note", "region", "historical_description"},
        )
        for row in result["items"]
    ]
    return result


@router.get("/places/{place_id}")
def get_place(place_id: int, connection: Connection = Depends(get_db)):
    place = connection.execute(
        """
        select p.id, p.source_name, p.latitude, p.longitude, p.location_note, p.region,
          p.historical_description, p.admin_overrides, p.admin_override_status,
          p.verification_status
        from app.places p
        where p.id=%s and p.verification_status='verified' and p.admin_archived_at is null
        """,
        (place_id,),
    ).fetchone()
    if place is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy địa điểm đã xác minh.")
    place = _apply_overrides(
        place,
        {"source_name", "latitude", "longitude", "location_note", "region", "historical_description"},
    )
    names = connection.execute(
        "select name, name_type, period_note from app.place_names where place_id=%s order by name",
        (place_id,),
    ).fetchall()
    events = connection.execute(
        CURRENT_VERSIONS
        + """
        select e.code, v.title, v.start_year, v.end_year
        from app.event_version_places vp
        join current_versions v on v.id=vp.event_version_id
        join app.events e on e.id=v.event_id
        where vp.place_id=%s and e.admin_archived_at is null
        order by v.start_year nulls last, e.code
        """,
        (place_id,),
    ).fetchall()
    figures = connection.execute(
        CURRENT_VERSIONS
        + """
        select distinct f.id, f.name
        from app.event_version_places vp
        join current_versions v on v.id=vp.event_version_id
        join app.events e on e.id=v.event_id
        join app.event_version_figures vf on vf.event_version_id=v.id
        join app.figures f on f.id=vf.figure_id
        where vp.place_id=%s and f.verification_status='verified'
          and f.admin_archived_at is null and e.admin_archived_at is null
        order by f.name
        """,
        (place_id,),
    ).fetchall()
    sources = connection.execute(
        "select s.id, s.title, s.authors, s.publisher, s.published_year, ps.printed_page, ps.file_page "
        "from app.place_sources ps join app.sources s on s.id=ps.source_id "
        "where ps.place_id=%s and ps.verification_status='verified' "
        "order by s.title, ps.file_page",
        (place_id,),
    ).fetchall()
    return {**place, "names": names, "events": events, "figures": figures, "sources": sources}


@router.get("/periods")
def list_periods(connection: Connection = Depends(get_db)):
    return connection.execute(
        "select id, name, start_year, end_year, sort_order from app.periods order by sort_order"
    ).fetchall()


@router.get("/dynasties")
def list_dynasties(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    q: str | None = None,
    connection: Connection = Depends(get_db),
):
    filters = ["verification_status='verified'"]
    params: list[Any] = []
    if q:
        filters.append("name ilike %s")
        params.append(f"%{q.strip()}%")
    where = " and ".join(filters)
    return _page_result(
        connection,
        f"select id, name, start_year, end_year, founder, capital from app.dynasties "
        f"where {where} order by start_year nulls last, name limit %s offset %s",
        f"select count(*) as total from app.dynasties where {where}",
        params,
        page,
        page_size,
    )


@router.get("/timeline")
def timeline(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    q: str | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
    connection: Connection = Depends(get_db),
):
    if year_from is not None and year_to is not None and year_from > year_to:
        raise HTTPException(status_code=422, detail="year_from phải nhỏ hơn hoặc bằng year_to.")
    return _event_list_query(
        connection,
        q=q,
        year_from=year_from,
        year_to=year_to,
        place_id=None,
        figure_id=None,
        event_type=None,
        status="published",
        sort="oldest",
        page=page,
        page_size=page_size,
    )


@router.get("/sources")
def list_sources(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    q: str | None = None,
    connection: Connection = Depends(get_db),
):
    filters: list[str] = []
    params: list[Any] = []
    if q:
        filters.append("(s.title ilike %s or coalesce(s.authors,'') ilike %s)")
        params.extend([f"%{q.strip()}%"] * 2)
    where = "where " + " and ".join(filters) if filters else ""
    return _page_result(
        connection,
        f"select s.id, s.title, s.authors, s.publisher, s.edition, s.published_year, s.url "
        f"from app.sources s {where} order by s.title limit %s offset %s",
        f"select count(*) as total from app.sources s {where}",
        params,
        page,
        page_size,
    )


@router.get("/sources/{source_id}")
def get_source(source_id: int, connection: Connection = Depends(get_db)):
    source = connection.execute(
        "select id, title, authors, publisher, edition, published_year, url, usage_scope "
        "from app.sources where id=%s",
        (source_id,),
    ).fetchone()
    if source is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy tư liệu.")
    documents = connection.execute(
        "select file_name, page_count, status from raw.pdf_documents where source_id=%s order by file_name",
        (source_id,),
    ).fetchall()
    event_pages = connection.execute(
        CURRENT_VERSIONS
        + """
        select e.code as event_code, v.title, c.printed_page, c.file_page
        from app.event_version_sources c
        join current_versions v on v.id=c.event_version_id
        join app.events e on e.id=v.event_id
        where c.source_id=%s and c.verified and e.admin_archived_at is null
        order by v.start_year nulls last, c.file_page
        """,
        (source_id,),
    ).fetchall()
    figure_pages = connection.execute(
        "select f.id, f.name, fs.printed_page, fs.file_page "
        "from app.figure_sources fs join app.figures f on f.id=fs.figure_id "
        "where fs.source_id=%s and fs.verification_status='verified' "
        "and f.verification_status='verified' and f.admin_archived_at is null "
        "order by f.name, fs.file_page",
        (source_id,),
    ).fetchall()
    place_pages = connection.execute(
        "select p.id, p.source_name, ps.printed_page, ps.file_page "
        "from app.place_sources ps join app.places p on p.id=ps.place_id "
        "where ps.source_id=%s and ps.verification_status='verified' "
        "and p.verification_status='verified' and p.admin_archived_at is null "
        "order by p.source_name, ps.file_page",
        (source_id,),
    ).fetchall()
    return {
        **source, "documents": documents, "event_pages": event_pages,
        "figure_pages": figure_pages, "place_pages": place_pages,
    }


@router.get("/published-content/{target_type}/{target_key}")
def published_content(
    target_type: Literal["event", "figure"],
    target_key: str,
    connection: Connection = Depends(get_db),
):
    draft = connection.execute(
        "select id,target_type,target_key,content_json,published_at "
        "from app.content_drafts where target_type=%s and target_key=%s "
        "and workflow_state='Published' and status='verified' "
        "order by published_at desc,id desc limit 1",
        (target_type, target_key),
    ).fetchone()
    if draft is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy nội dung đã xuất bản.")

    rows = connection.execute(
        """
        select c.id,c.section,c.sequence_no,c.claim_text,cs.start_char,cs.end_char,
          p.id as passage_id,p.text as passage_text,p.file_page,p.printed_page,
          d.source_id,s.title as source_title
        from app.content_draft_claims c
        left join app.content_draft_claim_sources cs on cs.claim_id=c.id
        left join raw.source_passages p on p.id=cs.evidence_id
        left join raw.pdf_documents d on d.id=p.document_id
        left join app.sources s on s.id=d.source_id
        where c.draft_id=%s
        order by c.section,c.sequence_no,cs.start_char,cs.end_char
        """,
        (draft["id"],),
    ).fetchall()
    claims: dict[int, dict[str, Any]] = {}
    for row in rows:
        claim = claims.setdefault(
            row["id"],
            {
                "section": row["section"],
                "sequence_no": row["sequence_no"],
                "claim_text": row["claim_text"],
                "citations": [],
            },
        )
        if row["passage_id"] is None or row["start_char"] is None or row["end_char"] is None:
            continue
        start = row["start_char"]
        end = row["end_char"]
        passage = row["passage_text"]
        if start < 0 or end <= start or end > len(passage) or not passage[start:end].strip():
            raise HTTPException(
                status_code=503,
                detail={
                    "code": "published_content_provenance_invalid",
                    "message": "Nội dung đã xuất bản có trích dẫn không hợp lệ.",
                },
            )
        claim["citations"].append({
            "source_id": row["source_id"],
            "source_title": row["source_title"],
            "passage_id": row["passage_id"],
            "file_page": row["file_page"],
            "printed_page": row["printed_page"],
            "source_quote": passage[start:end],
        })
    if not claims or any(not item["citations"] for item in claims.values()):
        raise HTTPException(
            status_code=503,
            detail={
                "code": "published_content_provenance_invalid",
                "message": "Nội dung đã xuất bản chưa có đầy đủ trích dẫn.",
            },
        )
    return {
        "target_type": draft["target_type"],
        "target_key": draft["target_key"],
        "content": draft["content_json"],
        "published_at": draft["published_at"],
        "claims": list(claims.values()),
    }


@router.get("/map/markers")
def map_markers(
    year: int | None = Query(default=None, ge=-10000, le=3000),
    connection: Connection = Depends(get_db),
):
    markers = connection.execute(
        """
        with current_versions as (
          select distinct on (v.event_id) v.*
          from app.event_versions v
          where v.status='published' and v.verification_status='verified' and not v.has_conflict
          order by v.event_id,v.version_no desc,v.id desc
        )
        select p.id as place_id,
          case when p.admin_override_status='verified'
            then coalesce(p.admin_overrides->>'source_name', p.source_name) else p.source_name end as name,
          case when p.admin_override_status='verified'
            then coalesce((p.admin_overrides->>'latitude')::numeric, p.latitude) else p.latitude end as latitude,
          case when p.admin_override_status='verified'
            then coalesce((p.admin_overrides->>'longitude')::numeric, p.longitude) else p.longitude end as longitude,
          case when p.admin_override_status='verified'
            then coalesce(p.admin_overrides->>'region', p.region) else p.region end as region,
          case when p.admin_override_status='verified'
            then coalesce(p.admin_overrides->>'location_note', p.location_note) else p.location_note end as location_note,
          count(distinct v.id) filter (where e.id is not null) as event_count,
          coalesce((
            select json_agg(json_build_object(
              'source_id',s.id,'title',s.title,'file_page',ps.file_page,
              'printed_page',ps.printed_page,'quote_text',ps.quote_text
            ) order by s.title,ps.file_page)
            from app.place_sources ps
            join app.sources s on s.id=ps.source_id
            where ps.place_id=p.id and ps.verification_status='verified'
          ), '[]'::json) as citations
        from app.places p
        left join app.event_version_places vp on vp.place_id=p.id
        left join current_versions v on v.id=vp.event_version_id
          and (%s::integer is null or (
            v.start_year is not null and v.start_year<=%s
            and coalesce(v.end_year,v.start_year)>=%s
          ))
        left join app.events e on e.id=v.event_id and e.admin_archived_at is null
        where p.verification_status='verified' and p.admin_archived_at is null
          and exists (
            select 1 from app.place_sources ps
            where ps.place_id=p.id and ps.verification_status='verified'
          )
          and (case when p.admin_override_status='verified'
            then coalesce((p.admin_overrides->>'latitude')::numeric, p.latitude) else p.latitude end) is not null
          and (case when p.admin_override_status='verified'
            then coalesce((p.admin_overrides->>'longitude')::numeric, p.longitude) else p.longitude end) is not null
        group by p.id
        having %s::integer is null or count(distinct v.id)>0
        order by name
        """,
        (year, year, year, year),
    ).fetchall()
    return {"items": markers, "year": year, "geographic_boundaries_available": False}


@router.get("/map/regions")
def map_regions(connection: Connection = Depends(get_db)):
    regions = connection.execute(
        "select region as id, region as name, count(*) as place_count "
        "from app.places where verification_status='verified' "
        "and admin_archived_at is null and region is not null "
        "group by region order by region"
    ).fetchall()
    return {"items": regions, "geographic_boundaries_available": False}


@router.get("/map/regions/{region_id}/events")
def map_region_events(
    region_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    connection: Connection = Depends(get_db),
):
    filters = [
        "e.admin_archived_at is null",
        "p.region=%s",
        "p.verification_status='verified'",
        "p.admin_archived_at is null",
    ]
    params: list[Any] = [region_id]
    where = " and ".join(filters)
    return _page_result(
        connection,
        CURRENT_VERSIONS
        + f"""
        select distinct e.code, v.title, v.start_year, v.end_year, v.summary
        from app.events e join current_versions v on v.event_id=e.id
        join app.event_version_places vp on vp.event_version_id=v.id
        join app.places p on p.id=vp.place_id
        where {where}
        order by v.start_year nulls last, e.code limit %s offset %s
        """,
        CURRENT_VERSIONS
        + f"""
        select count(distinct e.id) as total
        from app.events e join current_versions v on v.event_id=e.id
        join app.event_version_places vp on vp.event_version_id=v.id
        join app.places p on p.id=vp.place_id
        where {where}
        """,
        params,
        page,
        page_size,
    )


@router.get("/search")
def search(
    q: str = Query(min_length=1, max_length=200),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    connection: Connection = Depends(get_db),
):
    pattern = f"%{q.strip()}%"
    # UNION keeps a common result shape and applies one global page after combining types.
    union_sql = CURRENT_VERSIONS + """
      select 'event'::text as type, e.code::text as id, v.title as title,
             coalesce(v.summary, v.location_text, '') as summary
      from app.events e join current_versions v on v.event_id=e.id
      where e.admin_archived_at is null and (v.title ilike %s or coalesce(v.summary,'') ilike %s)
      union all
      select 'figure', f.id::text, f.name,
             coalesce(case when f.admin_override_status='verified'
               then f.admin_overrides->>'biography' else f.biography end, f.description, '')
      from app.figures f where f.verification_status='verified' and f.admin_archived_at is null
        and (f.name ilike %s or coalesce(f.description,'') ilike %s
             or coalesce(f.biography,'') ilike %s)
      union all
      select 'place', p.id::text,
             case when p.admin_override_status='verified'
               then coalesce(p.admin_overrides->>'source_name',p.source_name) else p.source_name end,
             coalesce(p.location_note,'')
      from app.places p where p.verification_status='verified' and p.admin_archived_at is null
        and (p.source_name ilike %s or exists (
          select 1 from app.place_names n where n.place_id=p.id and n.name ilike %s))
      union all
      select 'source', s.id::text, s.title, coalesce(s.authors,'')
      from app.sources s where s.title ilike %s or coalesce(s.authors,'') ilike %s
    """
    if not q.strip():
        raise HTTPException(status_code=422, detail="q không được để trống.")
    params: list[Any] = [pattern] * 9
    return _page_result(
        connection,
        f"select * from ({union_sql}) results order by title limit %s offset %s",
        f"select count(*) as total from ({union_sql}) results",
        params,
        page,
        page_size,
    )


@router.get("/relations/events/{code}", response_model=list[EventRelationPublic])
def event_relations(code: str, connection: Connection = Depends(get_db)):
    rows = connection.execute(
        """
        select r.relation_type,
               case when se.code=%s then te.code else se.code end as related_event_code,
               case when se.code=%s then tv.title else sv.title end as related_event_title,
               r.evidence_text,
               r.source_id,
               r.printed_page,
               r.file_page
        from app.event_relations r
        join app.events se on se.id=r.source_event_id
        join app.events te on te.id=r.target_event_id
        join lateral (
          select v.title from app.event_versions v
          where v.event_id=se.id and v.status='published'
            and v.verification_status='verified' and not v.has_conflict
          order by v.version_no desc,v.id desc limit 1
        ) sv on true
        join lateral (
          select v.title from app.event_versions v
          where v.event_id=te.id and v.status='published'
            and v.verification_status='verified' and not v.has_conflict
          order by v.version_no desc,v.id desc limit 1
        ) tv on true
        where (se.code=%s or te.code=%s)
          and se.admin_archived_at is null and te.admin_archived_at is null
        order by r.relation_type,related_event_code
        """,
        (code, code, code, code),
    ).fetchall()
    return [
        {
            "relation_type": row["relation_type"],
            "related_event_code": row["related_event_code"],
            "related_event_title": row["related_event_title"],
            "evidence_text": row["evidence_text"],
            "citation": {
                "source_id": row["source_id"],
                "printed_page": row["printed_page"],
                "file_page": row["file_page"],
            } if row["source_id"] is not None else None,
        }
        for row in rows
    ]


@router.get("/quizzes", response_model=PageResult[QuizSummary])
def quizzes(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    connection: Connection = Depends(get_db),
):
    total = connection.execute(
        "select count(*) as total from app.quizzes q "
        "where q.status='published'",
    ).fetchone()["total"]
    items = connection.execute(
        "select q.id,q.title,coalesce(q.difficulty,'medium') as difficulty,q.topic,'published' as status "
        "from app.quizzes q where q.status='published' order by q.title "
        "limit %s offset %s",
        (page_size, (page - 1) * page_size),
    ).fetchall()
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/quizzes/{quiz_id}", response_model=QuizDetail)
def quiz_detail(quiz_id: int, connection: Connection = Depends(get_db)):
    quiz = connection.execute(
        "select q.id,q.title,q.difficulty,q.topic,'published' as status "
        "from app.quizzes q where q.id=%s and q.status='published'",
        (quiz_id,),
    ).fetchone()
    if quiz is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy quiz đã xuất bản.")
    version = connection.execute(
        "select id,title from app.quiz_versions where quiz_id=%s and status='published' "
        "order by version_no desc limit 1",
        (quiz_id,),
    ).fetchone()
    if version is None:
        raise HTTPException(status_code=404, detail="Quiz chưa có phiên bản xuất bản.")
    questions = connection.execute(
        "select qv.id,qv.prompt "
        "from app.quiz_version_questions zvq "
        "join app.quiz_question_versions qv on qv.id=zvq.question_version_id "
        "where zvq.quiz_version_id=%s and qv.status='published' "
        "order by zvq.sort_order",
        (version["id"],),
    ).fetchall()
    public_questions = []
    for question in questions:
        options = connection.execute(
            "select id,text from app.quiz_options where question_version_id=%s order by sort_order,id",
            (question["id"],),
        ).fetchall()
        public_questions.append({"id": question["id"], "prompt": question["prompt"], "options": options, "citations": []})
    return {**quiz, "questions": public_questions}


@router.post("/quizzes/{quiz_id}/attempts", response_model=QuizAttemptStartResult)
def start_quiz_attempt(
    quiz_id: int,
    connection: Connection = Depends(get_db),
):
    version = connection.execute(
        "select v.id,v.time_limit_seconds from app.quiz_versions v "
        "join app.quizzes q on q.id=v.quiz_id "
        "where q.id=%s and q.status='published' and v.status='published' "
        "order by v.version_no desc limit 1",
        (quiz_id,),
    ).fetchone()
    if version is None:
        raise HTTPException(status_code=404, detail="Quiz chưa có phiên bản xuất bản.")
    token = secrets.token_urlsafe(32)
    deadline = (
        datetime.now(UTC) + timedelta(seconds=version["time_limit_seconds"])
        if version["time_limit_seconds"] is not None
        else None
    )
    created = connection.execute(
        "insert into app.quiz_attempts(quiz_version_id,attempt_token_hash,deadline_at) "
        "values (%s,%s,%s) returning id",
        (version["id"], hashlib.sha256(token.encode()).hexdigest(), deadline),
    ).fetchone()
    return {
        "attempt_id": created["id"],
        "attempt_token": token,
        "quiz_version_id": version["id"],
        "deadline_at": deadline,
    }


@router.post("/quiz-attempts/{attempt_id}/submit", response_model=QuizSubmitResult)
def submit_quiz_attempt(
    attempt_id: int,
    payload: QuizAttemptSubmitRequest,
    connection: Connection = Depends(get_db),
):
    token_hash = hashlib.sha256(payload.attempt_token.encode()).hexdigest()
    with connection.transaction():
        attempt = connection.execute(
            "select id,quiz_version_id,status,deadline_at "
            "from app.quiz_attempts where id=%s and attempt_token_hash=%s for update",
            (attempt_id, token_hash),
        ).fetchone()
        if attempt is None:
            raise HTTPException(status_code=401, detail="Attempt token không hợp lệ.")
        if attempt["status"] != "in_progress":
            raise HTTPException(status_code=409, detail="Attempt đã được nộp.")
        if attempt["deadline_at"] is not None and connection.execute(
            "select now()>%s as expired", (attempt["deadline_at"],)
        ).fetchone()["expired"]:
            raise HTTPException(status_code=409, detail="Attempt đã hết hạn.")
        questions = connection.execute(
            "select qv.id "
            "from app.quiz_version_questions zvq "
            "join app.quiz_question_versions qv on qv.id=zvq.question_version_id "
            "where zvq.quiz_version_id=%s",
            (attempt["quiz_version_id"],),
        ).fetchall()
        question_ids = {row["id"] for row in questions}
        submitted_ids = [answer.question_id for answer in payload.answers]
        if len(submitted_ids) != len(set(submitted_ids)):
            raise HTTPException(status_code=422, detail="Không được trả lời trùng câu hỏi.")
        if not set(submitted_ids) <= question_ids:
            raise HTTPException(status_code=422, detail="Câu trả lời không thuộc quiz attempt.")
        correct_count = 0
        for answer in payload.answers:
            options = connection.execute(
                "select id from app.quiz_options where question_version_id=%s",
                (answer.question_id,),
            ).fetchall()
            valid_options = {row["id"] for row in options}
            selected = set(answer.option_ids)
            if not selected or not selected <= valid_options:
                raise HTTPException(status_code=422, detail="Option không thuộc câu hỏi.")
            correct = {
                row["id"] for row in connection.execute(
                    "select id from app.quiz_options "
                    "where question_version_id=%s and is_correct",
                    (answer.question_id,),
                ).fetchall()
            }
            if selected == correct:
                correct_count += 1
            connection.execute(
                "insert into app.quiz_attempt_answers(attempt_id,question_version_id,is_correct) "
                "values (%s,%s,%s)",
                (attempt_id, answer.question_id, selected == correct),
            )
            for option_id in selected:
                connection.execute(
                    "insert into app.quiz_attempt_selected_options "
                    "(attempt_id,question_version_id,option_id) values (%s,%s,%s)",
                    (attempt_id, answer.question_id, option_id),
                )
        total = len(question_ids)
        score = round(correct_count * 100 / total, 2) if total else 0
        connection.execute(
            "update app.quiz_attempts set status='submitted',submitted_at=now(),"
            "correct_count=%s,total_count=%s,score_percent=%s where id=%s",
            (correct_count,total,score,attempt_id),
        )
    quiz_id = connection.execute(
        "select q.id from app.quiz_attempts a "
        "join app.quiz_versions v on v.id=a.quiz_version_id "
        "join app.quizzes q on q.id=v.quiz_id where a.id=%s",
        (attempt_id,),
    ).fetchone()["id"]
    return {"quiz_id": quiz_id, "correct": correct_count, "total": total, "score_percent": score}


@router.post("/quiz-attempts/{attempt_id}/result")
def quiz_attempt_result(
    attempt_id: int,
    payload: QuizAttemptResultRequest,
    connection: Connection = Depends(get_db),
):
    token_hash = hashlib.sha256(payload.attempt_token.encode()).hexdigest()
    attempt = connection.execute(
        "select id,status,correct_count,total_count,score_percent "
        "from app.quiz_attempts where id=%s and attempt_token_hash=%s",
        (attempt_id, token_hash),
    ).fetchone()
    if attempt is None:
        raise HTTPException(status_code=401, detail="Attempt token không hợp lệ.")
    if attempt["status"] != "submitted":
        raise HTTPException(status_code=409, detail="Attempt chưa được nộp.")
    return attempt
