-- Relation marts must contain only active, verified entities linked to each
-- event's current eligible version; source rows must carry verified citations.
with current_versions as (
    select v.*, row_number() over (
        partition by v.event_id order by v.version_no desc, v.id desc
    ) as version_rank
    from {{ source('app', 'event_versions') }} v
    where v.status = 'published'
      and v.verification_status = 'verified'
      and not v.has_conflict
),
expected as (
    select
        'figure'::text as relation_type,
        e.code as event_code,
        vf.figure_id::text as entity_id,
        null::bigint as source_id,
        null::integer as file_page,
        null::integer as printed_page
    from {{ source('app', 'events') }} e
    join current_versions v on v.event_id = e.id and v.version_rank = 1
    join {{ source('app', 'event_version_figures') }} vf on vf.event_version_id = v.id
    join {{ source('app', 'figures') }} f on f.id = vf.figure_id
    where e.admin_archived_at is null
      and f.verification_status = 'verified'
      and f.admin_archived_at is null

    union all

    select
        'place',
        e.code,
        vp.place_id::text,
        null::bigint,
        null::integer,
        null::integer
    from {{ source('app', 'events') }} e
    join current_versions v on v.event_id = e.id and v.version_rank = 1
    join {{ source('app', 'event_version_places') }} vp on vp.event_version_id = v.id
    join {{ source('app', 'places') }} p on p.id = vp.place_id
    where e.admin_archived_at is null
      and p.verification_status = 'verified'
      and p.admin_archived_at is null

    union all

    select
        'source',
        e.code,
        null::text,
        s.source_id::bigint,
        s.file_page::integer,
        s.printed_page::integer
    from {{ source('app', 'events') }} e
    join current_versions v on v.event_id = e.id and v.version_rank = 1
    join {{ source('app', 'event_version_sources') }} s on s.event_version_id = v.id
    where e.admin_archived_at is null
      and s.verified
),
actual as (
    select 'figure'::text as relation_type, event_code, figure_id::text as entity_id,
           null::bigint as source_id, null::integer as file_page, null::integer as printed_page
    from {{ ref('publish_event_figures') }}

    union all

    select 'place', event_code, place_id::text, null::bigint, null::integer, null::integer
    from {{ ref('publish_event_places') }}

    union all

    select 'source', event_code, null::text, source_id::bigint,
           file_page::integer, printed_page::integer
    from {{ ref('publish_event_sources') }}
),
actual_minus_expected as (
    select * from actual
    except
    select * from expected
),
expected_minus_actual as (
    select * from expected
    except
    select * from actual
)
select * from actual_minus_expected
union all
select * from expected_minus_actual
