"""The coordinator's view of its project: hb board's listing and the slots line hb start prints.

hb_coordinator calls these with its Board; this module never imports it back.
"""

from __future__ import annotations

from typing import Any

import hb_goals
from hb_slots import HOLDS_SLOT, read_policy
from hb_workers import agent_terminals, tab_key

DONE_SHOWN = 8
REPORT_CHARS = 240
STARTED_BY = {"person": "the person", "coordinator": "you"}
SECTIONS = (("doing", "In progress"), ("review", "Review (waits for the person)"), ("todo", "To do"), ("done", "Done lately"))


def project_tasks(board: Any, project_id: str) -> list[dict[str, Any]]:
    return board.sql(
        "select t.id, t.title, t.status, t.importance, t.machine, t.tab, t.report, t.report_kind, t.kind, t.goal_id, s.name as repo,"
        " (select string_agg(d.depends_on, ' ') from task_deps d join tasks u on u.id = d.depends_on"
        "   where d.task_id = t.id and u.status <> 'done') as waits_on,"
        " exists (select 1 from runs r where r.status = 'active' and r.task_ids ? t.id) as in_run"
        " from tasks t left join subprojects s on s.id = t.subproject_id"
        " where t.project_id = $1 and (t.status <> 'done' or t.done_at > now() - interval '2 days')"
        " order by t.done_at desc nulls first, t.position",
        [project_id],
    )


def slot_line(board: Any, project_id: str) -> str:
    try:
        policy = read_policy()
    except ValueError as error:
        return f"Slots: unknown ({error})"
    machines = board.sql(f"select t.machine, count(*)::int as busy from tasks t where {HOLDS_SLOT} and t.machine is not null group by t.machine", [])
    repos = board.sql(
        f"select s.name, count(t.id)::int as busy from subprojects s left join tasks t on t.subproject_id = s.id and {HOLDS_SLOT}"
        " where s.project_id = $1 group by s.name, s.position order by s.position",
        [project_id],
    )
    busy = {row["machine"]: row["busy"] for row in machines}
    parts = [f"{name} {busy.get(name, 0)}/{limit}" for name, limit in policy.machines.items()]
    repo_parts = [f"{row['name']} {row['busy']}/{policy.per_repo}" for row in repos]
    return f"Slots: {' · '.join(parts)}. Per repo: {' · '.join(repo_parts) or 'no repos'}"


def task_line(task: dict[str, Any], agents: dict[str, dict[str, Any]]) -> str:
    bits = [f"  {task['id']}  {task['title']}"]
    if task.get("repo"):
        bits.append(f"[{task['repo']}]")
    if task.get("goal_id"):
        bits.append(f"goal {task['goal_id']}")
    if task.get("kind") == "work":
        bits.append("session started by the person")
    if task.get("importance") not in (None, "normal"):
        bits.append(task["importance"])
    if task.get("waits_on") and task["status"] != "done":
        bits.append(f"waits on {task['waits_on']}")
    agent = agents.get(tab_key(task.get("tab"))) if task.get("tab") else None
    if agent:
        bits.append(f"agent {agent['address']} {agent['status']}")
    elif task.get("tab") and task["status"] != "done":
        bits.append(f"on {task.get('machine') or '?'}, no live agent")
    if task["status"] == "todo" and task.get("in_run"):
        bits.append("queued to start")
    line = "  ".join(bits)
    report = task.get("report") or ""
    if report:
        short = report if len(report) <= REPORT_CHARS else f"{report[:REPORT_CHARS]}…"
        line += f"\n        {task.get('report_kind') or 'note'}: {short}"
    return line


def active_runs(board: Any, project_id: str) -> list[dict[str, Any]]:
    return board.sql(
        "select r.id, r.machine, r.started_by, (select count(*)::int from tasks t where r.task_ids ? t.id and t.status <> 'done') as open_tasks"
        " from runs r where r.project_id = $1 and r.status = 'active' order by r.started_at",
        [project_id],
    )


def show_goals(board: Any, project_id: str) -> None:
    goals = hb_goals.active_goals(board, project_id)
    if goals:
        print("\nGoals")
        for goal in goals:
            print(f"  {goal['id']}  {goal['title']}  ({goal['open']} open)")
    done = hb_goals.done_goals(board, project_id)
    if done:
        print(f"\nGoals done in the last {hb_goals.DONE_GOAL_DAYS} days")
        for goal in done:
            print(f"  {goal['id']}  {goal['title']}  (done {goal['done_on']})")


def show_runs(board: Any, project_id: str) -> None:
    runs = active_runs(board, project_id)
    if runs:
        print("\nRuns (hb stop-run ID starts nothing more)")
        for run in runs:
            print(f"  {run['id']}  on {run['machine']}, started by {STARTED_BY.get(run['started_by'], run['started_by'])}, {run['open_tasks']} tasks not Done")


def show_board(board: Any, coordinator: dict[str, Any]) -> None:
    tasks = project_tasks(board, coordinator["project_id"])
    agents = agent_terminals(board)
    print(f"{coordinator['project']}: you coordinate it from {coordinator['machine']}")
    print(slot_line(board, coordinator["project_id"]))
    show_goals(board, coordinator["project_id"])
    show_runs(board, coordinator["project_id"])
    for status, label in SECTIONS:
        shown = [t for t in tasks if t["status"] == status][: DONE_SHOWN if status == "done" else None]
        if not shown:
            continue
        print(f"\n{label}")
        for task in shown:
            print(task_line(task, agents))
