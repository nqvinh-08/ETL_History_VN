-- Mục đích bảng: các nguồn và trang sách nhắc đến từng sự kiện (giữ đúng source_id và file_page).
select distinct event_code, source_id, printed_page, file_page
from {{ ref('int_events_matched') }}
