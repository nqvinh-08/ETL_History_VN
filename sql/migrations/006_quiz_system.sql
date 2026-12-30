create table if not exists app.quizzes (
    id bigserial primary key,
    code varchar(80) not null unique,
    title varchar(255) not null,
    description text,
    topic varchar(100),
    difficulty varchar(20) not null default 'medium'
        check (difficulty in ('easy','medium','hard')),
    status varchar(20) not null default 'draft'
        check (status in ('draft','published','archived')),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists app.quiz_versions (
    id bigserial primary key,
    quiz_id bigint not null references app.quizzes(id) on delete cascade,
    version_no int not null,
    title varchar(255) not null,
    time_limit_seconds int,
    status varchar(20) not null default 'draft'
        check (status in ('draft','published','archived')),
    created_at timestamptz not null default now(),
    unique (quiz_id, version_no)
);

create table if not exists app.quiz_questions (
    id bigserial primary key,
    quiz_id bigint not null references app.quizzes(id) on delete cascade,
    created_at timestamptz not null default now()
);

create table if not exists app.quiz_question_versions (
    id bigserial primary key,
    question_id bigint not null references app.quiz_questions(id) on delete cascade,
    version_no int not null,
    prompt text not null,
    explanation text,
    difficulty varchar(20) not null default 'medium'
        check (difficulty in ('easy','medium','hard')),
    topic varchar(100),
    status varchar(20) not null default 'draft'
        check (status in ('draft','published','archived')),
    created_at timestamptz not null default now(),
    unique (question_id, version_no)
);

create table if not exists app.quiz_options (
    id bigserial primary key,
    question_version_id bigint not null references app.quiz_question_versions(id) on delete cascade,
    text text not null,
    is_correct boolean not null default false,
    sort_order int not null default 0
);

create table if not exists app.quiz_question_sources (
    question_version_id bigint not null references app.quiz_question_versions(id) on delete cascade,
    source_id bigint not null references app.sources(id) on delete restrict,
    document_id bigint references raw.pdf_documents(id) on delete restrict,
    page_id bigint references raw.document_pages(id) on delete restrict,
    passage_id bigint references raw.source_passages(id) on delete restrict,
    quote_text text,
    unique (question_version_id, source_id, document_id, page_id, passage_id)
);

create table if not exists app.quiz_version_questions (
    quiz_version_id bigint not null references app.quiz_versions(id) on delete cascade,
    question_version_id bigint not null references app.quiz_question_versions(id) on delete restrict,
    sort_order int not null,
    primary key (quiz_version_id, question_version_id)
);

create table if not exists app.quiz_attempts (
    id bigserial primary key,
    quiz_version_id bigint not null references app.quiz_versions(id) on delete restrict,
    owner_id bigint references app.admin_users(id) on delete set null,
    attempt_token_hash varchar(64) not null unique,
    status varchar(20) not null default 'in_progress'
        check (status in ('in_progress','submitted','timed_out','abandoned')),
    started_at timestamptz not null default now(),
    deadline_at timestamptz,
    submitted_at timestamptz,
    correct_count int,
    total_count int,
    score_percent numeric(5,2)
);

create table if not exists app.quiz_attempt_answers (
    attempt_id bigint not null references app.quiz_attempts(id) on delete cascade,
    question_version_id bigint not null references app.quiz_question_versions(id) on delete restrict,
    is_correct boolean,
    primary key (attempt_id, question_version_id)
);

create table if not exists app.quiz_attempt_selected_options (
    attempt_id bigint not null,
    question_version_id bigint not null,
    option_id bigint not null references app.quiz_options(id) on delete restrict,
    primary key (attempt_id, question_version_id, option_id),
    foreign key (attempt_id, question_version_id)
        references app.quiz_attempt_answers(attempt_id, question_version_id)
        on delete cascade
);

create index if not exists idx_quiz_attempt_owner on app.quiz_attempts(owner_id, started_at desc);
create index if not exists idx_quiz_attempt_version on app.quiz_attempts(quiz_version_id, status);
create index if not exists idx_quiz_question_versions_status on app.quiz_question_versions(question_id, status, version_no desc);
