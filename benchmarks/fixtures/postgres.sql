-- PostgreSQL: DDL, a PL/pgSQL function, JSONB operators and an upsert.
create table if not exists app.accounts (
    id bigserial primary key,
    email text not null unique,
    profile jsonb not null default '{}'::jsonb,
    tags text[] default array[]::text[],
    created_at timestamptz not null default now()
);

create index if not exists accounts_profile_idx on app.accounts using gin (profile jsonb_path_ops);

create or replace function app.touch_account(p_email text, p_tag text)
returns bigint
language plpgsql
as $$
declare
    v_id bigint;
begin
    select id into v_id from app.accounts where email = p_email;
    return v_id;
end;
$$;

insert into app.accounts (email, profile, tags)
values ('a@example.com', '{"plan": "pro", "seats": 5}', array['beta'])
on conflict (email) do update
    set profile = app.accounts.profile || excluded.profile,
        tags = array(select distinct unnest(app.accounts.tags || excluded.tags))
returning id, profile ->> 'plan' as plan, (profile -> 'seats')::int as seats;
