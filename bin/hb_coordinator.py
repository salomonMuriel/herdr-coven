"""hb for a project's coordinator: the session whose tab is in the coordinators table.

hb calls this module with the helpers it shares (Board); it never imports hb back.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import hb_acted
import hb_edit
import hb_goals
import hb_project
import hb_rotate
import hb_tasks
from hb_board import show_board, slot_line
from hb_options import IMPORTANCE, parse
from hb_slots import read_policy
from hb_usage import USAGE
from hb_workers import accept, hc, tell

# What claude --model takes: an alias (opus), a full id, or one with a context suffix (opus[1m]).
MODEL_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._\[\]-]*$")
ASK_LABEL = "herdr.coordinator.ask"
ASKED_LABEL = "herdr.coordinator.asked"
# bin/herdr-ask clears the question when the person answers in the terminal.
ASK_MARKERS = Path.home() / ".cache/herdr-coven/coordinator-ask"


@dataclass
class Board:
    sql: Callable[[str, list[Any]], list[dict[str, Any]]]
    write: Callable[..., list[dict[str, Any]]]
    fail: Callable[[str], None]
    tool: Callable[[str], Any]
    machine: str
    new_id: Callable[[], str]
    nudge: Callable[[], None]


def find(board: Board, tab: str) -> dict[str, Any] | None:
    rows = board.sql(
        "select c.project_id, c.machine, c.tab, p.name as project from coordinators c join projects p on p.id = c.project_id"
        " where split_part(c.tab, '/', 2) = $1 or c.tab = $1 limit 1",
        [tab],
    )
    return rows[0] if rows else None


def add_task(board: Board, coordinator: dict[str, Any], args: list[str]) -> None:
    positional, options = parse(args)
    if not positional or not positional[0].strip():
        board.fail('usage: hb add "<title>" [notes] [--repo R] [--after ID]... [--importance I]')
    importance = options.get("importance", "normal")
    if importance not in IMPORTANCE:
        board.fail(f"importance is one of {', '.join(IMPORTANCE)}")
    project_id = coordinator["project_id"]
    subproject_id = hb_project.repo_id(board, project_id, options.get("repo"))
    goal = hb_goals.goal_id(board, project_id, options.get("goal"))
    task_id = board.new_id()
    title, notes = positional[0].strip(), " ".join(positional[1:]).strip()
    queries = [(
        "insert into tasks (id, project_id, subproject_id, title, notes, status, importance, needs_review, goal_id, position)"
        " values ($1, $2, $3, $4, $5, 'todo', $6, true, $7,"
        "   (select coalesce(min(position), 1) - 1 from tasks where project_id = $2 and status = 'todo'))",
        [task_id, project_id, subproject_id, title, notes, importance, goal],
    )]
    for upstream in options["after"]:
        queries.append((
            "insert into task_deps (task_id, depends_on) select $1, id from tasks where id = $2 and project_id = $3 on conflict do nothing",
            [task_id, upstream, project_id],
        ))
    board.write(queries, actor="coordinator")
    waits = f", waits on {' '.join(options['after'])}" if options["after"] else ""
    print(f"Added {title} ({task_id}) to To do{waits}")
    board.nudge()


def pick_machine(board: Board, coordinator: dict[str, Any], wanted: str | None) -> str:
    machine = wanted or coordinator["machine"]
    try:
        machines = read_policy().machines
    except ValueError as error:
        board.fail(str(error))
    if machine not in machines:
        board.fail(f"no machine {machine}; use one of {', '.join(machines)}")
    return machine


def startable(board: Board, project_id: str, ids: list[str]) -> list[dict[str, Any]]:
    rows = board.sql(
        "select id, title, status, subproject_id, tab from tasks where project_id = $1 and $2::jsonb ? id",
        [project_id, json.dumps(ids)],
    )
    by_id = {row["id"]: row for row in rows}
    for task_id in ids:
        task = by_id.get(task_id)
        if not task:
            board.fail(f"{task_id} isn't a task of this project")
        if task["status"] != "todo" or task.get("tab"):
            board.fail(f"{task['title']} ({task_id}) isn't in To do without an agent")
        if not task.get("subproject_id"):
            board.fail(f"{task['title']} ({task_id}) has no repo; set one with the person or add the task again")
    return [by_id[task_id] for task_id in ids]


# The window of that machine starts each task once a slot is free and what it waits on is Done.
def pick_model(board: Board, wanted: str | None) -> str | None:
    if wanted is not None and not MODEL_NAME.match(wanted):
        board.fail(f"{wanted!r} isn't a model name, like opus, sonnet or claude-opus-5-5")
    return wanted


def start_tasks(board: Board, coordinator: dict[str, Any], args: list[str]) -> None:
    ids, options = parse(args)
    if not ids:
        board.fail("usage: hb start ID... [--on MACHINE] [--auto] [--model MODEL]")
    machine = pick_machine(board, coordinator, options.get("on"))
    model = pick_model(board, options.get("model"))
    tasks = startable(board, coordinator["project_id"], ids)
    mode = "auto" if options.get("auto") else "plan"
    board.write([(
        "insert into runs (id, project_id, task_ids, machine, agent, started_by, permission_mode, model)"
        " values ($1, $2, $3::jsonb, $4, 'claude', 'coordinator', $5, $6)",
        [board.new_id(), coordinator["project_id"], json.dumps(ids), machine, mode, model],
    )], actor="coordinator")
    wake(board, machine)
    on_model = f" on {model}" if model else ""
    print(f"Starting on {machine}{' in Plan mode' if mode == 'plan' else ''}{on_model}: {', '.join(t['title'] for t in tasks)}")
    print(slot_line(board, coordinator["project_id"]))


def wake(board: Board, machine: str) -> None:
    if machine == board.machine:
        board.nudge()
        return
    try:
        hc(board, ["exec", "--on", machine, "sh", "-c", '"$HOME/.local/bin/herdr-app" do projects.pull'], timeout=15)
    except (OSError, subprocess.TimeoutExpired):
        print(f"{machine} didn't answer; its window starts the tasks when it next pulls")


# Leading arguments that are this project's task ids name the tasks the question is about.
def split_ask(board: Board, coordinator: dict[str, Any], args: list[str]) -> tuple[list[str], str]:
    words = [arg for arg in args if arg.strip()]
    candidates = words[:-1]
    rows = board.sql("select id from tasks where project_id = $1 and $2::jsonb ? id", [coordinator["project_id"], json.dumps(candidates)]) if candidates else []
    known = {row["id"] for row in rows}
    ids: list[str] = []
    while len(ids) < len(candidates) and candidates[len(ids)] in known:
        ids.append(candidates[len(ids)])
    return ids, " ".join(words[len(ids):]).strip()


def ask(board: Board, coordinator: dict[str, Any], terminal: str, args: list[str]) -> None:
    task_ids, text = split_ask(board, coordinator, args)
    asked = hc(board, ["label", terminal, f"{ASK_LABEL}={text}", f"{ASKED_LABEL}={int(time.time() * 1000)}"])
    if asked.returncode != 0:
        board.fail(f"hc label {terminal} failed: {asked.stderr.strip()}")
    own = os.environ.get("HC_TERMINAL_ID")
    if own:
        ASK_MARKERS.mkdir(parents=True, exist_ok=True)
        (ASK_MARKERS / own).write_text(terminal)
    hb_acted.mark(board, terminal, task_ids, told=False)
    print("Passed on to the person. Stop here; the answer comes to you as a message.")


def note(board: Board, coordinator: dict[str, Any], text: str) -> None:
    board.write([("update coordinators set note = $2, noted_at = now() where project_id = $1", [coordinator["project_id"], text])], actor="coordinator")
    print("Note saved")


# Commands that take the Board, the coordinator's row and the arguments.
COMMANDS: dict[str, Callable[[Board, dict[str, Any], list[str]], None]] = {
    "board": lambda board, coordinator, _args: show_board(board, coordinator),
    "add": add_task,
    "edit": hb_edit.edit,
    "after": hb_edit.after,
    "move": hb_edit.move,
    "restore": hb_edit.restore,
    "start": start_tasks,
    "stop-run": hb_edit.stop_run,
    "complete": hb_tasks.complete,
    "delete": hb_tasks.delete,
    "goal": hb_goals.goal_command,
    "file": hb_goals.file_task,
    "repo": hb_project.repo_command,
    "review": hb_project.set_review,
}


def run(board: Board, coordinator: dict[str, Any], terminal: str, command: str, args: list[str]) -> None:
    text = " ".join(args).strip()
    if command in COMMANDS:
        COMMANDS[command](board, coordinator, args)
    elif command == "show":
        print(f"Coordinator of {coordinator['project']} on {coordinator['machine']}")
    elif command == "tell":
        # A held message leaves the prompt open, so its item stays until the prompt is answered.
        if tell(board, coordinator, args):
            hb_acted.mark(board, terminal, args[:1], told=True)
    elif command == "accept":
        accept(board, coordinator, args)
        hb_acted.mark(board, terminal, args[:1], told=True)
    elif command in ("ask", "note") and not text:
        board.fail(f'usage: hb {command} "<text>"')
    elif command == "ask":
        ask(board, coordinator, terminal, args)
    elif command == "note":
        note(board, coordinator, text)
    elif command == "rotate":
        hb_rotate.rotate(board, coordinator, terminal)
    elif command == "done":
        board.fail("a coordinator doesn't finish; hb note what you did and wait for the next message")
    else:
        board.fail(f"unknown command {command}; hb --help lists them")
