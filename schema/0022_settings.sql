-- Board-wide choices both windows and the hub read, by key. `notify`: "everything" or
-- "coordinators" (only coordinators and sessions not started by a run sound, toast or push).
create table if not exists settings (
  key text primary key,
  value jsonb not null,
  updated_at timestamptz not null default now()
);
