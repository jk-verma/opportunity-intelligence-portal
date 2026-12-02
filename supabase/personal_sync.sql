-- Run in Supabase SQL Editor as project administrator.
-- Optional private cloud backup; public opportunities remain readable as before.
begin;
create table if not exists public.portal_personal_records (
  user_id uuid not null references auth.users(id) on delete cascade,
  record_key text not null check (length(record_key) between 1 and 2048),
  record jsonb not null check (jsonb_typeof(record)='object' and octet_length(record::text)<=200000),
  updated_at timestamptz not null default now(),
  primary key(user_id,record_key)
);
alter table public.portal_personal_records enable row level security;
revoke all on public.portal_personal_records from anon, authenticated;
grant select,insert,update,delete on public.portal_personal_records to authenticated;
drop policy if exists portal_owner on public.portal_personal_records;
create policy portal_owner on public.portal_personal_records for all to authenticated
using ((select auth.uid())=user_id) with check ((select auth.uid())=user_id);

-- Only the service role may acquire a refresh lease. The Edge Function verifies
-- the signed-in user and checks the administrator allowlist before invoking it.
create table if not exists public.portal_refresh_lease (
 user_id uuid primary key references auth.users(id) on delete cascade,
 requested_at timestamptz not null
);
alter table public.portal_refresh_lease enable row level security;
revoke all on public.portal_refresh_lease from anon,authenticated;
create or replace function public.portal_claim_refresh(p_user uuid)
returns boolean language plpgsql security definer set search_path='' as $$
declare claimed uuid;
begin
 insert into public.portal_refresh_lease(user_id,requested_at) values(p_user,now())
 on conflict(user_id) do update set requested_at=excluded.requested_at
 where public.portal_refresh_lease.requested_at < now()-interval '30 minutes'
 returning user_id into claimed;
 return claimed is not null;
end; $$;
revoke all on function public.portal_claim_refresh(uuid) from public,anon,authenticated;
grant execute on function public.portal_claim_refresh(uuid) to service_role;
commit;
