-- Pégalo completo en Supabase > SQL Editor > Run
create table public.estado (
  user_id uuid primary key default auth.uid() references auth.users on delete cascade,
  datos jsonb not null default '{}'
);
alter table public.estado enable row level security;
create policy "solo mi estado" on public.estado for all to authenticated
  using (user_id = auth.uid()) with check (user_id = auth.uid());
grant select, insert, update on public.estado to authenticated;

create table public.empresas (
  ats text not null check (ats in ('greenhouse','lever','ashby','smartrecruiters')),
  id text not null check (id ~ '^[A-Za-z0-9_.-]{1,80}$'),
  primary key (ats, id)
);
alter table public.empresas enable row level security;
create policy "lectura publica" on public.empresas for select using (true);
create policy "agregar con sesion" on public.empresas for insert to authenticated with check (true);
grant select on public.empresas to anon, authenticated;
grant insert on public.empresas to authenticated;
