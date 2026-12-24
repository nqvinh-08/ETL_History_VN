-- Mục đích bảng: mỗi sự kiện có bằng chứng trong sách một dòng, sẵn sàng nạp thành bản nháp.
select
    event_code, title, start_year,
    case when start_year < 0 then abs(start_year) || ' TCN' else 'năm ' || start_year end as date_text,
    case when bool_or(sentence ~* 'khoảng|có thể') then 'approximate' else 'exact' end as date_certainty,
    count(*) as evidence_count
from {{ ref('int_events_matched') }}
group by event_code, title, start_year
