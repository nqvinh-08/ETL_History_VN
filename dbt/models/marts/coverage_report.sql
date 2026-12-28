-- Mục đích bảng: báo độ phủ từng sự kiện trong event_catalog, số bằng chứng/nguồn và độ tin cậy nguồn tốt nhất.
with matched as (
    select
        event_code,
        count(*) as evidence_count,
        count(distinct source_id) as source_count,
        min(
            case lower(coalesce(reliability_tier, 'unverified'))
                when 'primary' then 1
                when 'secondary' then 2
                when 'tertiary' then 3
                when 'unverified' then 99
                else 50
            end
        ) as best_tier_rank
    from (
        select
            m.event_code,
            m.source_id,
            s.reliability_tier
        from {{ ref('int_events_matched') }} m
        left join {{ source('app', 'sources') }} s on s.id = m.source_id
    ) evidence
    group by event_code
)
select
    c.event_code,
    c.title,
    c.start_year,
    p.name as period_name,
    coalesce(m.evidence_count, 0) as evidence_count,
    coalesce(m.source_count, 0) as source_count,
    case m.best_tier_rank
        when 1 then 'primary'
        when 2 then 'secondary'
        when 3 then 'tertiary'
        when 99 then 'unverified'
        when 50 then 'other'
    end as best_reliability_tier,
    coalesce(m.evidence_count, 0) = 0 as missing_evidence,
    coalesce(m.source_count, 0) = 1 as single_source
from {{ ref('event_catalog') }} c
left join matched m on m.event_code = c.event_code
left join lateral (
    select name
    from {{ source('app', 'periods') }}
    where c.start_year between start_year and end_year
    order by sort_order
    limit 1
) p on true
