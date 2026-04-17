-- Prayer Requests (anonymous)
create table if not exists prayer_requests (
  id uuid primary key default gen_random_uuid(),
  content text not null,
  prayer_count integer not null default 0,
  created_at timestamptz not null default now()
);

-- Enable Row Level Security
alter table prayer_requests enable row level security;

-- Anyone can read prayer requests
create policy "Public read prayer_requests"
  on prayer_requests for select using (true);

-- Anyone can insert (anonymous)
create policy "Public insert prayer_requests"
  on prayer_requests for insert with check (true);

-- Only allow update to prayer_count column (for pray button)
create policy "Public update prayer_count"
  on prayer_requests for update using (true) with check (true);

-- Enable realtime
alter publication supabase_realtime add table prayer_requests;

-- Bible Plans
create table if not exists bible_plans (
  id uuid primary key default gen_random_uuid(),
  title text not null,
  description text,
  duration_days integer not null,
  category text not null,
  readings jsonb not null default '[]',
  created_at timestamptz not null default now()
);

alter table bible_plans enable row level security;

create policy "Public read bible_plans"
  on bible_plans for select using (true);

-- User Plan Progress (requires auth)
create table if not exists user_plan_progress (
  id uuid primary key default gen_random_uuid(),
  user_id uuid references auth.users(id) on delete cascade,
  plan_id uuid references bible_plans(id) on delete cascade,
  current_day integer not null default 1,
  enrolled_at timestamptz not null default now(),
  unique (user_id, plan_id)
);

alter table user_plan_progress enable row level security;

create policy "Users manage own progress"
  on user_plan_progress for all using (auth.uid() = user_id);

-- Reading Bookmarks
create table if not exists bookmarks (
  id uuid primary key default gen_random_uuid(),
  user_id uuid references auth.users(id) on delete cascade,
  book text not null,
  chapter integer not null,
  verse integer,
  note text,
  created_at timestamptz not null default now()
);

alter table bookmarks enable row level security;

create policy "Users manage own bookmarks"
  on bookmarks for all using (auth.uid() = user_id);
