alter table answer_reports add unique (answer_id, session_id);

alter table unanswered add unique (question_text, scheme, semester, branch);

alter table answers add column created_at timestamptz not null default now();
