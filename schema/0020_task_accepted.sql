-- When the person accepted a task in Review through its project's coordinator (hb accept).
-- The agent's next hb done then merges past review and code review and moves it to Done.
alter table tasks add column if not exists accepted_at timestamptz;
