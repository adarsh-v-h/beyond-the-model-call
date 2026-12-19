create table documents (
    id bigint generated always as identity primary key,
    title text not null,
    file_path text not null,
    uploaded_by text not null,
    uploaded_at timestamptz not null default now(),
    issued_on date,
    status text not null check (status in ('pending', 'approved', 'withdrawn'))
);

create table chunks (
    id bigint generated always as identity primary key,
    document_id bigint references documents on delete cascade,
    scheme text,
    semester text,
    branch text,
    category text,
    text text not null,
    page_no int,
    embedding vector(384),
    embedding_model text,
    valid_until timestamptz,
    status text not null default 'pending'
        check (status in ('pending', 'approved', 'replaced', 'withdrawn'))
);

create table answers (
    id bigint generated always as identity primary key,
    scheme text,
    semester text,
    branch text,
    category text,
    answer_text text not null,
    is_valid boolean not null default true,
    expires_at timestamptz,
    hit_count int not null default 0,
    is_manual boolean not null default false
);

create table question_variants (
    id bigint generated always as identity primary key,
    answer_id bigint references answers on delete cascade,
    scheme text,
    semester text,
    branch text,
    question_text text not null,
    cleaned_text text not null,
    embedding vector(384),
    embedding_model text,
    status text not null default 'original'
        check (status in ('original', 'reviewed')),
    unique (scheme, semester, branch, cleaned_text)
);

create table answer_sources (
    answer_id bigint references answers on delete cascade,
    chunk_id bigint references chunks on delete cascade,
    primary key (answer_id, chunk_id)
);

create table answer_blocks (
    answer_id bigint references answers on delete cascade,
    chunk_id bigint references chunks on delete cascade,
    primary key (answer_id, chunk_id)
);

create table chunk_overrides (
    old_chunk_id bigint references chunks on delete cascade,
    new_chunk_id bigint references chunks on delete cascade,
    primary key (old_chunk_id, new_chunk_id)
);

create table unanswered (
    id bigint generated always as identity primary key,
    question_text text,
    scheme text,
    semester text,
    branch text,
    asked_count int not null default 1
);

create table answer_reports (
    answer_id bigint references answers on delete cascade,
    session_id text not null,
    reported_at timestamptz not null default now()
);

create table query_log (
    id bigint generated always as identity primary key,
    asked_at timestamptz not null default now(),
    question_text text,
    scheme text,
    semester text,
    branch text,
    path text not null check (path in ('exact', 'new', 'fallback', 'clarify', 'error')),
    model_calls int not null default 0,
    best_score real,
    answer_id bigint references answers on delete set null,
    ms int
);

create table categories (
    name text primary key
);

create table category_samples (
    id bigint generated always as identity primary key,
    category text references categories,
    sample_question text not null,
    embedding vector(384)
);

create table branches (
    code text primary key,
    name text not null,
    spellings text[] not null
);
