-- Mục đích bảng: chỉ công bố phiên bản sự kiện đã được người duyệt xác minh.
with published_versions as (
    select v.*, row_number() over (
        partition by v.event_id order by v.version_no desc, v.id desc
    ) as version_rank
    from {{ source('app', 'event_versions') }} v
    where v.status = 'published'
      and v.verification_status = 'verified'
      and not v.has_conflict
)
select
    e.code as event_code,
    v.title,
    v.summary,
    v.content,
    v.event_type,
    v.start_year,
    v.end_year,
    v.date_text,
    v.date_certainty,
    v.location_text,
    v.context,
    v.root_cause,
    v.direct_cause,
    v.objectives,
    v.forces,
    v.direct_result,
    v.long_term_impact,
    v.historical_significance,
    v.historical_lessons
from {{ source('app', 'events') }} e
join published_versions v on v.event_id = e.id and v.version_rank = 1
where e.admin_archived_at is null
