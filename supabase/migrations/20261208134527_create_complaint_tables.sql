-- جداول «بلاغات المدينة». يكتب فيها ويقرأ منها خادم التطبيق فقط.
-- كل الجداول مقفلة عن الواجهة العامة: RLS مفعّلة بلا أي سياسة، ولا صلاحيات لـ anon وauthenticated.

create table public.complaints (
  id text primary key,
  created_at timestamptz not null,
  source text not null check (source in ('chat', 'form', 'dataset')),
  source_ref text not null default '',
  text text not null,
  district text not null default '',
  location text not null default '',
  image_path text not null default '',
  image_dhash text not null default '',
  status text not null check (status in ('pending_analysis', 'in_review', 'auto_routed', 'in_progress', 'closed')),
  route text not null check (route in ('auto', 'human_review')),
  priority text not null check (priority in ('critical', 'high', 'normal')),
  department text not null default '',
  urgency text not null check (urgency in ('urgent', 'non_urgent', 'uncertain')),
  ai_model text not null default '',
  analysis jsonb,
  decision jsonb not null,
  quality jsonb,
  examples jsonb not null default '[]'::jsonb,
  error text not null default '',
  employee_department text not null default '',
  employee_urgency text not null default '' check (employee_urgency in ('', 'urgent', 'non_urgent', 'uncertain'))
);
comment on table public.complaints is 'البلاغات. نتيجة Gemini الأصلية لا تتغير، وتعديل الموظف في employee_department وemployee_urgency';
create unique index complaints_source_ref_key on public.complaints (source_ref) where source_ref <> '';
create index complaints_created_at_idx on public.complaints (created_at desc, id desc);

create table public.events (
  id bigint generated always as identity primary key,
  complaint_id text not null references public.complaints (id) on delete cascade,
  at timestamptz not null,
  action text not null,
  detail text not null
);
comment on table public.events is 'سجل الإجراءات على كل بلاغ';
create index events_complaint_id_idx on public.events (complaint_id, id);

create table public.link_reviews (
  a text not null references public.complaints (id) on delete cascade,
  b text not null references public.complaints (id) on delete cascade,
  kind text not null check (kind in ('duplicate', 'correlation')),
  verdict text not null check (verdict in ('confirmed', 'dismissed')),
  at timestamptz not null,
  primary key (a, b, kind),
  check (a <> b)
);
comment on table public.link_reviews is 'قرار الموظف في أزواج البلاغات المكررة أو المترابطة';
create index link_reviews_b_idx on public.link_reviews (b);

create table public.followups (
  id bigint generated always as identity primary key,
  complaint_id text not null references public.complaints (id) on delete cascade,
  at timestamptz not null,
  image_path text not null,
  comparison jsonb not null
);
comment on table public.followups is 'صور ما بعد الإصلاح ونتيجة مقارنتها';
create index followups_complaint_id_idx on public.followups (complaint_id, id);

alter table public.complaints enable row level security;
alter table public.events enable row level security;
alter table public.link_reviews enable row level security;
alter table public.followups enable row level security;

revoke all on table public.complaints, public.events, public.link_reviews, public.followups from public, anon, authenticated;
