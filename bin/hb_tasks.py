"""A coordinator deletes or completes tasks: hb delete and hb complete.

A delete goes through the window of this machine (`herdr-app do projects.coordinator-delete-<id>`),
which closes the task's sessions before it deletes the row. hb_coordinator calls these with its
Board; this module never imports it back.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from typing import Any

from hb_workers import agent_terminals, tab_key

# A bare lowercase word reads as an id, so a mistyped id fails instead of becoming the note.
ID_SHAPE = re.compile(r"^[0-9a-z]+$")
BUSY = ("working", "blocked")
DELETE_WAIT_SECONDS = 20


def complain(message: str) -> None:
    print(f"hb: {message}", file=sys.stderr)


def split_args(args: list[str], with_note: bool) -> tuple[list[str], str, bool]:
    """The ids, the note (the last argument when it isn't shaped like an id) and --yes."""
    yes = "--yes" in args
    positional = [arg for arg in args if arg != "--yes"]
    note = ""
    if with_note and positional and not ID_SHAPE.match(positional[-1]):
        note = positional.pop().strip()
    return positional, note, yes


def lookup(board: Any, project_id: str, ids: list[str]) -> dict[str, dict[str, Any]]:
    tasks = board.sql(
        "select t.id, t.title, t.status, t.tab, t.machine, s.name as repo from tasks t"
        " left join subprojects s on s.id = t.subproject_id where t.project_id = $1 and $2::jsonb ? t.id",
        [project_id, json.dumps(ids)],
    )
    parts = board.sql(
        "select r.task_id, r.tab, r.machine, s.name as repo from task_repos r join subprojects s on s.id = r.subproject_id"
        " where $1::jsonb ? r.task_id and r.tab is not null order by r.position",
        [json.dumps([task["id"] for task in tasks])],
    )
    found = {task["id"]: {**task, "parts": [task]} for task in tasks}
    for part in parts:
        found[part["task_id"]]["parts"].append(part)
    return found


def known_tasks(board: Any, coordinator: dict[str, Any], ids: list[str]) -> tuple[list[dict[str, Any]], bool]:
    found = lookup(board, coordinator["project_id"], ids)
    failed = False
    for task_id in ids:
        if task_id not in found:
            complain(f"{task_id} isn't a task of this project; nothing done for it")
            failed = True
    return [found[task_id] for task_id in dict.fromkeys(ids) if task_id in found], failed


def open_sessions(task: dict[str, Any], agents: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    sessions = []
    for part in task["parts"]:
        agent = agents.get(tab_key(part.get("tab"))) if part.get("tab") else None
        if agent:
            sessions.append({"repo": part.get("repo") or "no repo", "machine": part.get("machine") or "?", "status": agent["status"]})
    return sessions


def session_lines(sessions: list[dict[str, Any]]) -> str:
    lines = []
    for session in sessions:
        agent = f", agent {session['status']}" if session["status"] in BUSY else ""
        lines.append(f"    {session['repo']} on {session['machine']}{agent}")
    return "\n".join(lines)


def herdr_do(board: Any, command: str) -> str | None:
    """None when this machine's window took the command, else why not."""
    herdr_app = board.tool("herdr-app")
    if not herdr_app:
        return "herdr-app not found"
    try:
        result = subprocess.run([herdr_app, "do", f"projects.{command}"], capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired) as error:
        return f"herdr-app didn't answer: {error}"
    try:
        error = json.loads(result.stdout or "{}").get("error")
    except ValueError:
        error = None
    if result.returncode != 0 or error:
        return error or result.stderr.strip() or f"herdr-app exited with code {result.returncode}"
    return None


def wait_until_deleted(board: Any, ids: list[str]) -> set[str]:
    """The ids still on the board when the wait ran out."""
    deadline = time.monotonic() + DELETE_WAIT_SECONDS
    while True:
        rows = board.sql("select id from tasks where $1::jsonb ? id", [json.dumps(ids)])
        left = {row["id"] for row in rows}
        if not left or time.monotonic() >= deadline:
            return left
        time.sleep(1)


def delete(board: Any, coordinator: dict[str, Any], args: list[str]) -> None:
    ids, _, yes = split_args(args, with_note=False)
    if not ids:
        board.fail("usage: hb delete ID... [--yes]")
    tasks, failed = known_tasks(board, coordinator, ids)
    agents = agent_terminals(board)
    sent: list[dict[str, Any]] = []
    for task in tasks:
        sessions = open_sessions(task, agents)
        if sessions and not yes:
            print(f"{task['title']} ({task['id']}) has open sessions; hb delete {task['id']} --yes stops their agents and closes them:")
            print(session_lines(sessions))
            continue
        error = herdr_do(board, f"coordinator-delete{'-yes' if yes else ''}-{task['id']}")
        if error:
            complain(f"{task['title']} ({task['id']}): the window didn't take the delete: {error}")
            failed = True
            continue
        sent.append(task)
    left = wait_until_deleted(board, [task["id"] for task in sent]) if sent else set()
    for task in sent:
        if task["id"] in left and not yes:
            complain(f"{task['title']} ({task['id']}) wasn't deleted: the window sees open sessions;"
                     f" tell the person, and once they agree run hb delete {task['id']} --yes")
            failed = True
        elif task["id"] in left:
            print(f"{task['title']} ({task['id']}): closing its sessions; the window deletes it once they have closed"
                  " (a session on a machine that is offline closes when it answers)")
        else:
            print(f"Deleted {task['title']} ({task['id']}); hb restore {task['id']} brings it back")
    if failed:
        sys.exit(1)


def finish(board: Any, task: dict[str, Any], note: str) -> None:
    if note:
        query = ("update tasks set status = 'done', done_at = now(), report = $2, report_kind = 'done',"
                 " reported_at = now(), updated_at = now() where id = $1 and status <> 'done'")
        board.write([(query, [task["id"], note])], actor="coordinator")
        return
    board.write([("update tasks set status = 'done', done_at = now(), updated_at = now() where id = $1 and status <> 'done'",
                  [task["id"]])], actor="coordinator")


def complete(board: Any, coordinator: dict[str, Any], args: list[str]) -> None:
    ids, note, yes = split_args(args, with_note=True)
    if not ids:
        board.fail('usage: hb complete ID... ["<note>"] [--yes]')
    tasks, failed = known_tasks(board, coordinator, ids)
    agents = agent_terminals(board)
    for task in tasks:
        if task["status"] == "done":
            print(f"{task['title']} ({task['id']}) is already Done")
            continue
        busy = [s for s in open_sessions(task, agents) if s["status"] in BUSY]
        if busy and not yes:
            print(f"{task['title']} ({task['id']}) has agents at work; hb complete {task['id']} --yes stops them:")
            print(session_lines(busy))
            continue
        finish(board, task, note)
        if not busy:
            print(f"{task['title']} ({task['id']}): moved to Done; its sessions close once they are quiet")
            continue
        error = herdr_do(board, f"coordinator-close-{task['id']}")
        if error:
            complain(f"{task['title']} ({task['id']}): moved to Done, but the window didn't stop its agents: {error}")
            failed = True
            continue
        print(f"{task['title']} ({task['id']}): moved to Done; its agents stop and its sessions close")
    board.nudge()
    if failed:
        sys.exit(1)
