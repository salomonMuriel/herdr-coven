"""A coordinator changes tasks: hb edit, hb after, hb move, hb restore and hb stop-run.

The same columns the window writes (mods/projects/store.js, deps.js, history.js,
run-actions.js), so History logs them and Undo or Restore works on them. hb_coordinator calls
these with its Board; this module never imports it back.
"""

from __future__ import annotations

import json
from typing import Any

import hb_goals
from hb_options import IMPORTANCE, one_of, parse
from hb_project import project_task, repo_id, review_default
from hb_tasks import lookup, open_sessions, session_lines
from hb_workers import agent_terminals

BASES = ("main", "stack")
REVIEW_KINDS = ("none", "person")
MOVES = ("todo", "doing", "review")
STATUS_LABEL = {"todo": "To do", "doing": "In progress", "review": "Review", "done": "Done"}
EDIT_USAGE = ("usage: hb edit ID [--title T] [--notes N] [--importance I] [--repo R] [--goal G|none]"
              " [--review none|person] [--base main|stack]")


def edit_fields(board: Any, project_id: str, task: dict[str, Any], options: dict[str, Any]) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    if "title" in options:
        if not options["title"].strip():
            board.fail("a task's title can't be empty")
        fields["title"] = options["title"].strip()
    if "notes" in options:
        fields["notes"] = options["notes"].strip()
    if "importance" in options:
        fields["importance"] = one_of(board, options["importance"], IMPORTANCE, "importance")
    if "repo" in options:
        if task.get("tab"):
            board.fail(f"{task['title']} ({task['id']}) has a session in its repo; its repo can't change now")
        fields["subproject_id"] = repo_id(board, project_id, options["repo"])
    if "goal" in options:
        fields["goal_id"] = hb_goals.goal_id(board, project_id, options["goal"])
    if "review" in options:
        wanted = one_of(board, options["review"], REVIEW_KINDS, "review") == "person"
        # A choice that matches the project's default is stored as no override (overrideFor in review.js).
        fields["needs_review"] = None if wanted == review_default(board, project_id) else wanted
        fields["code_review"] = None
    if "base" in options:
        fields["base"] = one_of(board, options["base"], BASES, "base")
    return fields


def edit(board: Any, coordinator: dict[str, Any], args: list[str]) -> None:
    positional, options = parse(args)
    if len(positional) != 1:
        board.fail(EDIT_USAGE)
    project_id = coordinator["project_id"]
    task = project_task(board, project_id, positional[0])
    fields = edit_fields(board, project_id, task, options)
    if not fields:
        board.fail(EDIT_USAGE)
    sets = [f"{column} = ${index + 3}" for index, column in enumerate(fields)]
    queries = [(
        f"update tasks set {', '.join(sets)}, updated_at = now() where id = $1 and project_id = $2",
        [task["id"], project_id, *fields.values()],
    )]
    if "subproject_id" in fields:
        queries.append(("delete from task_repos where task_id = $1 and subproject_id = $2 and tab is null",
                        [task["id"], fields["subproject_id"]]))
    board.write(queries, actor="coordinator")
    print(f"Edited {fields.get('title', task['title'])} ({task['id']}): {', '.join(options_named(fields))}")
    board.nudge()


def options_named(fields: dict[str, Any]) -> list[str]:
    names = {"subproject_id": "repo", "goal_id": "goal", "needs_review": "review", "code_review": None}
    return [names.get(column, column) for column in fields if names.get(column, column)]


def project_deps(board: Any, project_id: str) -> dict[str, list[str]]:
    rows = board.sql(
        "select d.task_id, d.depends_on from task_deps d join tasks t on t.id = d.task_id where t.project_id = $1",
        [project_id],
    )
    graph: dict[str, list[str]] = {}
    for row in rows:
        graph.setdefault(row["task_id"], []).append(row["depends_on"])
    return graph


# wouldCycle in mods/projects/deps.js: `start` already reaches `target` through "waits on" edges.
def reaches(graph: dict[str, list[str]], start: str, target: str) -> bool:
    seen: set[str] = set()
    stack = [start]
    while stack:
        node = stack.pop()
        if node == target:
            return True
        if node in seen:
            continue
        seen.add(node)
        stack.extend(graph.get(node, []))
    return False


def after(board: Any, coordinator: dict[str, Any], args: list[str]) -> None:
    positional, options = parse(args)
    wanted = list(dict.fromkeys(positional[1:]))
    if not positional or (options.get("none") and wanted) or (not options.get("none") and not wanted):
        board.fail("usage: hb after ID DEP... | hb after ID --none")
    project_id = coordinator["project_id"]
    task = project_task(board, project_id, positional[0])
    if task["id"] in wanted:
        board.fail(f"{task['id']} can't wait on itself")
    found = {row["id"] for row in board.sql("select id from tasks where project_id = $1 and $2::jsonb ? id",
                                            [project_id, json.dumps(wanted)])} if wanted else set()
    unknown = [dep for dep in wanted if dep not in found]
    if unknown:
        board.fail(f"{', '.join(unknown)} isn't a task of this project; nothing changed")
    graph = project_deps(board, project_id)
    graph.pop(task["id"], None)
    cycles = [dep for dep in wanted if reaches(graph, dep, task["id"])]
    if cycles:
        board.fail(f"{', '.join(cycles)} already waits on {task['id']}, so that would be a cycle; nothing changed")
    board.write([
        ("delete from task_deps where task_id = $1 and not ($2::jsonb ? depends_on)", [task["id"], json.dumps(wanted)]),
        ("insert into task_deps (task_id, depends_on) select $1, d from jsonb_array_elements_text($2::jsonb) d on conflict do nothing",
         [task["id"], json.dumps(wanted)]),
    ], actor="coordinator")
    print(f"{task['title']} ({task['id']}) waits on {' '.join(wanted) if wanted else 'nothing'}")
    board.nudge()


def move(board: Any, coordinator: dict[str, Any], args: list[str]) -> None:
    positional, options = parse(args)
    if len(positional) != 2:
        board.fail("usage: hb move ID todo|doing|review [--yes]")
    status = positional[1]
    if status == "done":
        board.fail("Done goes through hb complete ID, which also stops its agents")
    one_of(board, status, MOVES, "the column")
    project_id = coordinator["project_id"]
    task = project_task(board, project_id, positional[0])
    if task["status"] == status:
        print(f"{task['title']} ({task['id']}) is already in {STATUS_LABEL[status]}")
        return
    sessions = open_sessions(lookup(board, project_id, [task["id"]])[task["id"]], agent_terminals(board)) if status == "todo" else []
    if sessions and not options.get("yes"):
        print(f"{task['title']} ({task['id']}) has open sessions; hb move {task['id']} todo --yes moves it back anyway"
              " and leaves them open:")
        print(session_lines(sessions))
        return
    # updateQuery in store.js: out of Done clears done_at and the cleanup line.
    board.write([(
        "update tasks set status = $3, done_at = null, cleanup = null, cleanup_kind = null, updated_at = now(),"
        " position = (select coalesce(max(c.position), -1) + 1 from tasks c where c.project_id = $2 and c.status = $3 and c.id <> $1)"
        " where id = $1 and project_id = $2",
        [task["id"], project_id, status],
    )], actor="coordinator")
    print(f"Moved {task['title']} ({task['id']}) from {STATUS_LABEL[task['status']]} to {STATUS_LABEL[status]}")
    board.nudge()


# A repo or goal removed since the delete would fail the insert, so the task comes back without it.
def without_missing_links(board: Any, row: dict[str, Any]) -> dict[str, Any]:
    links = {"subproject_id": "subprojects", "goal_id": "goals"}
    kept = dict(row)
    for column, table in links.items():
        if kept.get(column) and not board.sql(f"select id from {table} where id = $1", [kept[column]]):
            kept[column] = None
    return kept


# restore in mods/projects/history.js: the deleted row and its dependencies, without its session.
def restore(board: Any, coordinator: dict[str, Any], args: list[str]) -> None:
    if len(args) != 1:
        board.fail("usage: hb restore ID")
    task_id, project_id = args[0], coordinator["project_id"]
    if board.sql("select id from tasks where id = $1", [task_id]):
        board.fail(f"{task_id} is on the board; hb restore brings back a deleted task")
    events = board.sql(
        "select before from task_events where task_id = $1 and project_id = $2 and kind = 'deleted' order by at desc, id desc limit 1",
        [task_id, project_id],
    )
    if not events:
        board.fail(f"no deleted task {task_id} in this project's history")
    before = events[0]["before"]
    before = json.loads(before) if isinstance(before, str) else before
    row = without_missing_links(board, before["row"])
    board.write([
        ("select set_config('herdr.restoring', $1, true)", [task_id]),
        ("insert into tasks select * from jsonb_populate_record(null::tasks, $1::jsonb) on conflict (id) do nothing", [json.dumps(row)]),
        ("update tasks set tab = null where id = $1", [task_id]),
        ("insert into task_deps (task_id, depends_on) select $1, d from jsonb_array_elements_text($2::jsonb) d"
         " where exists (select 1 from tasks where id = d) on conflict do nothing", [task_id, json.dumps(before.get("waits_on") or [])]),
        ("insert into task_deps (task_id, depends_on) select b, $1 from jsonb_array_elements_text($2::jsonb) b"
         " where exists (select 1 from tasks where id = b) on conflict do nothing", [task_id, json.dumps(before.get("blocks") or [])]),
    ], actor="coordinator")
    print(f"Restored {row.get('title', task_id)} ({task_id}) to {STATUS_LABEL.get(row.get('status'), row.get('status'))}, without its sessions")
    board.nudge()


# stopRun in mods/projects/run-actions.js: the run starts nothing more; started tasks go on.
def stop_run(board: Any, coordinator: dict[str, Any], args: list[str]) -> None:
    if len(args) != 1:
        board.fail("usage: hb stop-run RUNID")
    rows = board.write([(
        "update runs set status = 'stopped', ended_at = now() where id = $1 and project_id = $2 and status = 'active' returning id",
        [args[0], coordinator["project_id"]],
    )], actor="coordinator")
    if not rows:
        board.fail(f"{args[0]} isn't an active run of this project; hb board lists them")
    print(f"Stopped the run {args[0]}; its tasks already started keep going")
    board.nudge()
