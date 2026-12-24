-- Mục đích bảng: mỗi dòng là một lần một câu nhắc đến một năm; năm TCN là số âm.
with found as (
    select s.*, m.match
    from {{ ref('int_sentences') }} s
    cross join lateral regexp_matches(
        s.sentence,
        '(?:[Nn]ăm\s+(\d{1,4})(?!\d)(?!\s*(?:tuổi|năm|vạn|nghìn|ngàn))(\s*TCN)?|(\d{2,4})\s*(TCN)|[Nn]ăm\s+(?:Giáp|Ất|Bính|Đinh|Mậu|Kỷ|Canh|Tân|Nhâm|Quý)\s+\S+\s*\((\d{1,4})(\s*TCN)?\))',
        'g'
    ) as m(match)
)
select distinct
    document_id, source_id, file_name, file_page, printed_page, chapter_no, sentence_no, sentence,
    coalesce(match[1], match[3], match[5])::int
        * case when coalesce(match[2], match[4], match[6]) is null then 1 else -1 end as year
from found
where coalesce(match[1], match[3], match[5])::int <= 3000
