-- Mục đích bảng: mỗi dòng là một trang tài liệu từ bất kỳ PDF nào, giữ source_id và file_page để truy xuất nguồn.
select
    d.id as document_id,
    d.source_id,
    d.file_name,
    p.file_page,
    coalesce(p.printed_page, p.file_page) as printed_page,
    c.chapter_no,
    c.chapter_name,
    p.body,
    p.footnotes
from {{ source('raw', 'document_pages') }} p
join {{ source('raw', 'pdf_documents') }} d on d.id = p.document_id
left join {{ ref('chapters') }} c
  on p.printed_page between c.first_page and c.last_page
  and (
      c.file_name_pattern is null
      or lower(d.file_name) like lower(replace(c.file_name_pattern, '*', '%'))
  )
where length(trim(p.body)) > 0
