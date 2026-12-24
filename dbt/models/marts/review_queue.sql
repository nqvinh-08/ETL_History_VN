-- Mục đích bảng: danh sách để người duyệt đối chiếu; mỗi sự kiện tối đa 3 câu bằng chứng.
with ranked as (
    select *, row_number() over (
        partition by event_code order by printed_page, file_page, sentence_no) as rn
    from {{ ref('int_events_matched') }}
)
select
    k.event_code,
    k.title,
    k.start_year,
    r.rn as evidence_no,
    r.file_name,
    r.printed_page,
    r.file_page,
    r.sentence,
    case when r.event_code is null then 'khong_tim_thay' else 'cho_duyet' end as review_status
from {{ ref('event_catalog') }} k
left join ranked r on r.event_code = k.event_code and r.rn <= 3
