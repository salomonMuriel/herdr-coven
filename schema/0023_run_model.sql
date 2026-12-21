-- The model Claude Code starts a run's agents on (`claude --model`), for those sessions only.
-- Null starts them on the machine's default (runs from the window, and hb start without --model).
alter table runs add column if not exists model text;
