alter table unanswered add column category text;

alter table query_log add column kind text;

create table events (
    id bigint generated always as identity primary key,
    occurred_at timestamptz not null default now(),
    event_name text not null,
    outcome text not null check (outcome in ('success', 'failure')),
    actor_type text not null check (actor_type in ('admin', 'student', 'system')),
    target_type text,
    target_id bigint,
    data jsonb not null default '{}'
);
