-- A project's goals: the few outcomes it works toward, set by the person or proposed by its
-- coordinator. Tasks hang under one with goal_id.
create table if not exists goals (
  id text primary key,
  project_id text not null references projects(id) on delete cascade,
  title text not null,
  notes text not null default '',
  status text not null default 'active' check (status in ('active', 'done')),
  position double precision not null default 0,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  done_at timestamptz
);
create index if not exists goals_project on goals (project_id);

alter table tasks add column if not exists goal_id text references goals(id) on delete set null;

-- kind: 'task' (planned on the board or by a coordinator) or 'work' (made for a session that
-- started without a task, and closed when the session goes).
alter table tasks add column if not exists kind text not null default 'task';
alter table tasks drop constraint if exists tasks_kind_check;
alter table tasks add constraint tasks_kind_check check (kind in ('task', 'work'));
