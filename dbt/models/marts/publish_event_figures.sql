-- Mục đích bảng: nhân vật xuất hiện cùng câu với sự kiện (gợi ý, cần người kiểm tra).
select distinct e.event_code, f.id as figure_id
from {{ ref('int_events_matched') }} e
join {{ ref('figures') }} f on e.sentence ~* f.keywords
