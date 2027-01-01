create table blocks (
    id bigint generated always as identity primary key,
    document_id bigint not null references documents on delete cascade,
    page_no int not null,
    position int not null,
    kind text not null check (kind in ('heading', 'text', 'caption', 'table', 'chart', 'image')),
    title text,
    area int[],
    text text not null default '',
    content jsonb,
    image_key text,
    to_check int not null default 0,
    unique (document_id, page_no, position)
);

alter table chunks add column block_id bigint references blocks on delete set null;

create index on chunks (block_id);
