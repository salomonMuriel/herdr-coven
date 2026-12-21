"""A coordinator and its workers: their terminals, messages to them, accepting their work,
and the follow-ups they propose.

hb_coordinator and hb call these with a Board; this module never imports either back.
"""

from __future__ import annotations

import json
import subprocess
import time
from typing import Any

# Mirrors COORDINATOR_PREFIX in mods/projects/coordinator-labels.js; bin/herdr-ask skips these.
COORDINATOR_PREFIX = "[coordinator]"
# Mirrors PROPOSAL_PREFIX in mods/projects/coordinator-events.js, which passes these notes on.
PROPOSAL_PREFIX = "Proposes follow-up: "
# Mirrors HELD_PREFIX in mods/projects/held-due.js.
HELD_PREFIX = "herdr.held."
VERIFIED_LEVELS = ("live-ui", "tests", "types-only", "none")
DONE_FIELDS = {"--verified": "Verified", "--concerns": "Concerns", "--followups": "Follow-ups"}

MERGE_MESSAGE = ("The person accepted this task. Rebase on the default branch if needed, merge your branch into it and push, "
                 "then run hb done with the merge commit. Don't deploy.")


def hc(board: Any, args: list[str], timeout: int = 20) -> subprocess.CompletedProcess[str]:
    path = board.tool("hc")
    if not path:
        board.fail("hc not found")
    return subprocess.run([path, *args], capture_output=True, text=True, timeout=timeout)


# Task tabs are stored as "machine/tab"; each agent terminal carries its own tab in herdr.tab.
def agent_terminals(board: Any) -> dict[str, dict[str, Any]]:
    listing = hc(board, ["ls", "--json"])
    if listing.returncode != 0:
        return {}
    found: dict[str, dict[str, Any]] = {}
    for terminal in json.loads(listing.stdout or "{}").get("terminals", []):
        if not terminal.get("status"):
            continue
        info = hc(board, ["get", terminal["address"], "--json"])
        if info.returncode != 0:
            continue
        tab = (json.loads(info.stdout).get("labels") or {}).get("herdr.tab")
        if tab:
            found[tab] = {"address": terminal["address"], "status": terminal["status"]}
    return found


def tab_key(tab: str | None) -> str:
    return (tab or "").split("/")[-1]


# Coordinators often start their text with the prefix themselves.
def without_prefix(message: str) -> str:
    while message.startswith(COORDINATOR_PREFIX):
        message = message[len(COORDINATOR_PREFIX):].lstrip()
    return message


def find_agent(board: Any, coordinator: dict[str, Any], task_id: str) -> tuple[dict[str, Any], str | None]:
    """The task's row with its agent's address and status, and an error when it has no live agent."""
    rows = board.sql("select title, tab, status from tasks where id = $1 and project_id = $2", [task_id, coordinator["project_id"]])
    if not rows:
        board.fail(f"{task_id} isn't a task of this project")
    if not rows[0].get("tab"):
        return rows[0], f"{rows[0]['title']} has no agent"
    agent = agent_terminals(board).get(tab_key(rows[0]["tab"]))
    if not agent:
        return rows[0], f"{rows[0]['title']} has no live agent"
    return {**rows[0], **agent}, None


def worded(message: str) -> str:
    return f"{COORDINATOR_PREFIX} {without_prefix(message)}"


def send(board: Any, row: dict[str, Any], message: str) -> str | None:
    sent = hc(board, ["send", row["address"], worded(message)], timeout=60)
    if sent.returncode != 0:
        return f"hc send {row['address']} failed: {sent.stderr.strip()} (a blocked agent takes hc keys)"
    return None


def deliver(board: Any, coordinator: dict[str, Any], task_id: str, message: str) -> tuple[dict[str, Any], str | None]:
    """The task's row and an error, or None when its agent got the message."""
    row, error = find_agent(board, coordinator, task_id)
    return row, error or send(board, row, message)


# The window of the agent's machine sends held messages once the prompt clears (mods/projects/held-messages.js).
def hold(board: Any, row: dict[str, Any], message: str) -> None:
    labelled = hc(board, ["label", row["address"], f"{HELD_PREFIX}{time.time_ns() // 1000}={worded(message)}"], timeout=10)
    if labelled.returncode != 0:
        board.fail(f"{row['title']} is blocked on a prompt and the message couldn't be held: {labelled.stderr.strip()}")


def blocked_now(board: Any, row: dict[str, Any]) -> bool:
    agent = agent_terminals(board).get(tab_key(row.get("tab")))
    return bool(agent) and agent["status"] == "blocked"


def tell(board: Any, coordinator: dict[str, Any], args: list[str]) -> bool:
    """True once the agent has the message, False when it is held for after its prompt."""
    if len(args) < 2:
        board.fail('usage: hb tell ID "<message>"')
    message = " ".join(args[1:]).strip()
    row, error = find_agent(board, coordinator, args[0])
    if error:
        board.fail(error)
    error = None if row["status"] == "blocked" else send(board, row, message)
    if row["status"] == "blocked" or (error and blocked_now(board, row)):
        hold(board, row, message)
        print(f"{row['title']} ({row['address']}) is blocked on a prompt: the message is held and goes in once the prompt is "
              f"answered. Read the prompt with hc read {row['address']}.")
        return False
    if error:
        board.fail(error)
    queued = "; it's working, so the message is queued until its next step" if row["status"] == "working" else ""
    print(f"Sent to {row['title']} ({row['address']}){queued}")
    return True


# bin/hb finishes an accepted task on its agent's next hb done, past review.
def accept(board: Any, coordinator: dict[str, Any], args: list[str]) -> None:
    if len(args) != 1:
        board.fail("usage: hb accept ID")
    rows = board.sql("select title, status from tasks where id = $1 and project_id = $2", [args[0], coordinator["project_id"]])
    if not rows or rows[0]["status"] != "review":
        board.fail(f"{args[0]} isn't a task in Review in this project")
    # Written before the message, so an agent that merges fast already finds it; undone if the message fails.
    board.write([("update tasks set accepted_at = now(), updated_at = now() where id = $1", [args[0]])], actor="coordinator")
    sent, error = deliver(board, coordinator, args[0], MERGE_MESSAGE)
    if error:
        board.write([("update tasks set accepted_at = null where id = $1", [args[0]])], actor="coordinator")
        board.fail(f"{error}; not accepted")
    print(f"{sent['title']}: accepted; its agent merges, and its hb done moves it to Done")


def coordinator_live(board: Any, project_id: str) -> bool:
    rows = board.sql("select tab from coordinators where project_id = $1", [project_id])
    return bool(rows) and tab_key(rows[0]["tab"]) in agent_terminals(board)


def coordinated(board: Any, task: dict[str, Any]) -> bool:
    rows = board.sql(
        "select exists (select 1 from runs where status = 'active' and started_by = 'coordinator' and task_ids ? $1) as in_run",
        [task["id"]],
    )
    return bool(rows and rows[0].get("in_run")) and coordinator_live(board, task["project_id"])


# A worker's follow-up goes to its coordinator, who decides whether it becomes a task. It becomes
# a report event of the worker's task, leaving the card's report alone, and the coordinator's
# window passes it on from task_events.
def propose(board: Any, task: dict[str, Any], title: str, notes: str) -> bool:
    if not coordinated(board, task):
        return False
    detail = f": {notes}" if notes else ""
    board.write([(
        "select task_event(t, 'report', null, jsonb_build_object('kind', 'note', 'text', $2::text)) from tasks t where t.id = $1",
        [task["id"], f"{PROPOSAL_PREFIX}{title}{detail}"],
    )])
    return True


# The summary, then one line per field given: hb done "<summary>" --verified tests --concerns "...".
def done_text(args: list[str], fail: Any) -> str:
    summary: list[str] = []
    fields: list[str] = []
    index = 0
    while index < len(args):
        label = DONE_FIELDS.get(args[index])
        if not label:
            summary.append(args[index])
            index += 1
            continue
        if index + 1 >= len(args):
            fail(f"{args[index]} needs a value")
        value = args[index + 1].strip()
        if label == "Verified" and value not in VERIFIED_LEVELS:
            fail(f"--verified is one of {', '.join(VERIFIED_LEVELS)}")
        fields.append(f"{label}: {value}")
        index += 2
    return "\n".join([" ".join(summary).strip(), *fields]).strip()
