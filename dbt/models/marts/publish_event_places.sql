-- Mục đích bảng: địa danh đã được liên kết với sự kiện đã xác minh và xuất bản.
with published_versions as (
    select v.*, row_number() over (
        partition by v.event_id order by v.version_no desc, v.id desc
    ) as version_rank
    from {{ source('app', 'event_versions') }} v
    where v.status = 'published'
      and v.verification_status = 'verified'
      and not v.has_conflict
)
select distinct e.code as event_code, p.id as place_id
from {{ source('app', 'events') }} e
join published_versions v on v.event_id = e.id and v.version_rank = 1
join {{ source('app', 'event_version_places') }} vp on vp.event_version_id = v.id
join {{ source('app', 'places') }} p on p.id = vp.place_id
where e.admin_archived_at is null
  and p.verification_status = 'verified'
  and p.admin_archived_at is null
