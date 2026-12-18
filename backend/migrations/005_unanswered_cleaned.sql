alter table unanswered drop constraint unanswered_question_text_scheme_semester_branch_key;

alter table unanswered add column cleaned_text text;

update unanswered
set cleaned_text = rtrim(
    ltrim(regexp_replace(lower(coalesce(question_text, '')), '\s+', ' ', 'g')), '?.! '
);

update unanswered u
set asked_count = merged.asked_count
from (
    select min(id) as id, sum(asked_count) as asked_count
    from unanswered
    group by cleaned_text, scheme, semester, branch
) merged
where u.id = merged.id;

delete from unanswered
where id not in (
    select min(id) from unanswered group by cleaned_text, scheme, semester, branch
);

alter table unanswered alter column cleaned_text set not null;

alter table unanswered add unique (cleaned_text, scheme, semester, branch);
