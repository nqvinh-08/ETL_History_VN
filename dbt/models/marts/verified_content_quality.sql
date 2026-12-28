-- Mục đích bảng: kiểm kê trường trống và số nguồn của các sự kiện đã xác minh/xuất bản.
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
    v.start_year,
    v.end_year,
    v.start_year is null as missing_start_year,
    nullif(trim(v.summary), '') is null as missing_summary,
    nullif(trim(v.content), '') is null as missing_content,
    nullif(trim(v.location_text), '') is null as missing_location,
    count(distinct s.source_id) as source_count,
    count(distinct s.source_id) = 1 as single_source,
    min(
        case lower(coalesce(src.reliability_tier, 'unverified'))
            when 'primary' then 1
            when 'secondary' then 2
            when 'tertiary' then 3
            when 'unverified' then 99
            else 50
        end
    ) as best_reliability_tier_rank
from {{ source('app', 'events') }} e
join published_versions v on v.event_id = e.id and v.version_rank = 1
left join {{ source('app', 'event_version_sources') }} s
    on s.event_version_id = v.id and s.verified
left join {{ source('app', 'sources') }} src on src.id = s.source_id
group by e.code, v.title, v.start_year, v.end_year, v.summary, v.content, v.location_text
