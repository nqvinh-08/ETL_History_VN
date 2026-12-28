-- Mục đích bảng: nội dung LLM đã được duyệt, kèm quote ngắn có offset tới bằng chứng nguồn.
with eligible_drafts as (
    select d.id
    from {{ source('app', 'content_drafts') }} d
    where d.status = 'verified'
      and (
          (
              d.target_type = 'event'
              and exists (
                  select 1
                  from {{ source('app', 'events') }} e
                  join {{ source('app', 'event_versions') }} v on v.event_id = e.id
                  where e.code = d.target_key
                    and v.status = 'published'
                    and v.verification_status = 'verified'
                    and not v.has_conflict
              )
          )
          or (
              d.target_type = 'figure'
              and exists (
                  select 1
                  from {{ source('app', 'figures') }} f
                  where f.verification_status = 'verified'
                    and (f.name = d.target_key or f.id::text = d.target_key)
              )
          )
      )
      and not exists (
          select 1
          from {{ source('app', 'content_draft_claims') }} c
          left join {{ source('app', 'content_draft_claim_sources') }} cs on cs.claim_id = c.id
          where c.draft_id = d.id
          group by c.id
          having count(cs.evidence_id) = 0
      )
)
select
    d.id as draft_id,
    d.target_type,
    d.target_key,
    d.source_chapter,
    c.section,
    c.sequence_no,
    c.claim_text,
    p.id as evidence_id,
    s.title as source_title,
    p.file_page,
    p.printed_page,
    cs.start_char,
    cs.end_char,
    left(
        substring(p.text from cs.start_char + 1 for cs.end_char - cs.start_char),
        240
    ) || case when cs.end_char - cs.start_char > 240 then '...' else '' end as source_quote
from eligible_drafts ed
join {{ source('app', 'content_drafts') }} d on d.id = ed.id
join {{ source('app', 'content_draft_claims') }} c on c.draft_id = d.id
join {{ source('app', 'content_draft_claim_sources') }} cs on cs.claim_id = c.id
join {{ source('raw_evidence', 'source_passages') }} p on p.id = cs.evidence_id
join {{ source('raw', 'pdf_documents') }} doc on doc.id = p.document_id
join {{ source('app', 'sources') }} s on s.id = doc.source_id
where cs.start_char >= 0
  and cs.end_char > cs.start_char
  and cs.end_char <= length(p.text)
