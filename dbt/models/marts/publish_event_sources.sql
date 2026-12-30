-- Mục đích bảng: nguồn đã được duyệt cho các phiên bản sự kiện được công bố.
with published_versions as (
    select v.*, row_number() over (
        partition by v.event_id order by v.version_no desc, v.id desc
    ) as version_rank
    from {{ source('app', 'event_versions') }} v
    where v.status = 'published'
      and v.verification_status = 'verified'
      and not v.has_conflict
)
select distinct
    e.code as event_code,
    s.source_id,
    s.printed_page,
    s.file_page
from {{ source('app', 'events') }} e
join published_versions v on v.event_id = e.id and v.version_rank = 1
join {{ source('app', 'event_version_sources') }} s on s.event_version_id = v.id
where e.admin_archived_at is null
  and s.verified
