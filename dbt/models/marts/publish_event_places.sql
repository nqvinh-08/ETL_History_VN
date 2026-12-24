-- Mục đích bảng: địa danh xuất hiện cùng câu với sự kiện (gợi ý, cần người kiểm tra).
select distinct e.event_code, p.id as place_id
from {{ ref('int_events_matched') }} e
join {{ ref('places') }} p on e.sentence ilike '%' || p.name || '%'
