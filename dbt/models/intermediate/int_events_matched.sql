-- Mục đích bảng: các câu làm bằng chứng cho từng sự kiện trong danh mục (đúng năm và có từ khóa).
select
    k.event_code,
    k.title,
    k.start_year,
    y.source_id,
    y.file_name,
    y.file_page,
    y.printed_page,
    y.chapter_no,
    y.sentence_no,
    y.sentence
from {{ ref('event_catalog') }} k
join {{ ref('int_year_mentions') }} y
  on y.year = k.start_year and y.sentence ~* k.keywords
