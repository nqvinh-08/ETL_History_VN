-- Mục đích bảng: mỗi dòng là một câu, giữ thông tin nguồn (source_id, file_page, printed_page) để trích dẫn.
select
    p.document_id,
    p.source_id,
    p.file_name,
    p.file_page,
    p.printed_page,
    p.chapter_no,
    s.ord as sentence_no,
    trim(s.sentence) as sentence
from {{ ref('stg_pdf__pages') }} p
cross join lateral regexp_split_to_table(p.body, '(?<=[.!?])\s+') with ordinality as s(sentence, ord)
where length(trim(s.sentence)) between 20 and 800
