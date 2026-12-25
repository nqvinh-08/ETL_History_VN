-- Mục đích các bảng được tạo:
--   1. raw.source_passages: Lưu đoạn bằng chứng theo tài liệu, phiên bản file, mục/chương và trang PDF; giữ lịch sử khi nguồn được nạp lại.
--   2. raw.llm_generation_cache: Cache JSON trả về của nhà cung cấp theo model, prompt và hash đầu vào.
--   3. app.content_drafts: Lưu bài do LLM soạn ở trạng thái needs_review, không tự xuất bản.
--   4. app.content_draft_claims: Tách từng ý trong bài để kiểm tra và duyệt độc lập.
--   5. app.content_draft_claim_sources: Liên kết từng ý với offset của quote nguyên văn trong đoạn bằng chứng.

create table if not exists raw.source_passages (
    id bigserial primary key,
    document_id bigint not null references raw.pdf_documents(id) on delete cascade,
    source_file_hash varchar(64) not null,
    file_page int not null check (file_page > 0),
    printed_page int,
    chapter_heading text,
    section_heading text,
    passage_no int not null check (passage_no > 0),
    text text not null check (length(text) > 0),
    text_hash varchar(64) not null,
    created_at timestamptz not null default now(),
    unique (document_id, source_file_hash, file_page, passage_no, text_hash)
);

create index if not exists idx_raw_source_passages_document_page
    on raw.source_passages(document_id, source_file_hash, file_page, passage_no);
create index if not exists idx_raw_source_passages_chapter
    on raw.source_passages(chapter_heading, section_heading);

create table if not exists raw.llm_generation_cache (
    cache_key varchar(64) primary key,
    provider varchar(64) not null,
    model varchar(120) not null,
    prompt_version varchar(40) not null,
    input_hash varchar(64) not null,
    response_json jsonb not null,
    created_at timestamptz not null default now()
);

create table if not exists app.content_drafts (
    id bigserial primary key,
    target_type varchar(12) not null check (target_type in ('event', 'figure')),
    target_key varchar(200) not null,
    source_chapter text not null default '',
    provider varchar(64) not null,
    model varchar(120) not null,
    prompt_version varchar(40) not null,
    input_hash varchar(64) not null,
    content_json jsonb not null,
    status varchar(20) not null default 'needs_review'
        check (status in ('needs_review', 'verified', 'rejected')),
    created_at timestamptz not null default now(),
    unique (target_type, target_key, source_chapter, input_hash)
);

create table if not exists app.content_draft_claims (
    id bigserial primary key,
    draft_id bigint not null references app.content_drafts(id) on delete cascade,
    section varchar(20) not null
        check (section in ('context', 'causes', 'developments', 'results', 'significance',
                           'biography', 'career', 'contributions')),
    sequence_no int not null check (sequence_no > 0),
    claim_text text not null check (length(claim_text) > 0),
    unique (draft_id, section, sequence_no)
);

create table if not exists app.content_draft_claim_sources (
    claim_id bigint not null references app.content_draft_claims(id) on delete cascade,
    evidence_id bigint not null references raw.source_passages(id) on delete restrict,
    start_char int not null check (start_char >= 0),
    end_char int not null check (end_char > start_char),
    primary key (claim_id, evidence_id, start_char, end_char)
);
