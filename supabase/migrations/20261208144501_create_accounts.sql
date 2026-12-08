-- الحسابات والجلسات والتنبيهات، وربط البلاغ بصاحبه. مقفلة عن الواجهة العامة مثل بقية الجداول.

create table public.users (
  id text primary key,
  email text not null check (email = lower(email)),
  name text not null,
  role text not null check (role in ('citizen', 'employee', 'admin')),
  password_hash text not null,
  active boolean not null default true,
  must_change_password boolean not null default false,
  created_at timestamptz not null,
  prefs jsonb not null default '{}'::jsonb
);
comment on table public.users is 'حسابات المواطنين والموظفين. كلمة المرور محفوظة بصيغة scrypt ولا يمكن قراءتها';
-- البريد الواحد يصلح لحساب مواطن وحساب موظف منفصلين
create unique index users_email_per_portal on public.users (email, (role = 'citizen'));

create table public.sessions (
  token_hash text primary key,
  user_id text not null references public.users (id) on delete cascade,
  expires_at timestamptz not null
);
comment on table public.sessions is 'جلسات الدخول. يُحفظ ملخص الرمز فقط، فلا يصلح محتوى الجدول للدخول';
create index sessions_user_id_idx on public.sessions (user_id);
create index sessions_expires_at_idx on public.sessions (expires_at);

create table public.notifications (
  id bigint generated always as identity primary key,
  user_id text not null references public.users (id) on delete cascade,
  complaint_id text not null references public.complaints (id) on delete cascade,
  at timestamptz not null,
  kind text not null check (kind in ('status', 'reply', 'urgent', 'review')),
  detail text not null default '',
  seen boolean not null default false
);
comment on table public.notifications is 'تنبيهات المواطن عن بلاغاته، وتنبيهات الموظف عن البلاغات الجديدة';
create index notifications_user_id_idx on public.notifications (user_id, id desc);
create index notifications_complaint_id_idx on public.notifications (complaint_id);

alter table public.complaints add column citizen_id text references public.users (id) on delete set null;
create index complaints_citizen_id_idx on public.complaints (citizen_id, created_at desc);
alter table public.events add column actor text not null default '';

alter table public.users enable row level security;
alter table public.sessions enable row level security;
alter table public.notifications enable row level security;
revoke all on table public.users, public.sessions, public.notifications from public, anon, authenticated;
