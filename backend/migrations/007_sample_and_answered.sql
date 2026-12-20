alter table documents add column is_sample boolean not null default false;

alter table unanswered add column answered_by bigint references documents;
