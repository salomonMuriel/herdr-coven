"""What a coordinator last did about each task, kept on its own terminal for the window.

The window's coordinator watch (mods/projects/coordinator-items.js) closes a task's open item once
its coordinator acted on the task after the item opened: hb tell and hb accept (told), or hb ask
naming the task (passed on to the person).
"""

from __future__ import annotations

import json
import subprocess
import time
from typing import Any

from hb_workers import hc

# Mirrors ACTED_LABEL in mods/projects/coordinator-labels.js.
ACTED_LABEL = "herdr.coordinator.acted"
KEPT = 100


def current_marks(board: Any, terminal: str) -> dict[str, dict[str, int]]:
    info = hc(board, ["get", terminal, "--json"], timeout=10)
    if info.returncode != 0:
        raise RuntimeError(info.stderr.strip() or f"hc get {terminal} failed")
    raw = (json.loads(info.stdout or "{}").get("labels") or {}).get(ACTED_LABEL) or "{}"
    try:
        marks = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return marks if isinstance(marks, dict) else {}


def with_marks(marks: dict[str, dict[str, int]], task_ids: list[str], told: bool, now: int) -> dict[str, dict[str, int]]:
    updated = dict(marks)
    for task_id in task_ids:
        entry = {**updated.pop(task_id, {}), "acted": now}
        if told:
            entry["told"] = now
        updated[task_id] = entry
    newest = sorted(updated.items(), key=lambda item: item[1].get("acted", 0))[-KEPT:]
    return dict(newest)


def mark(board: Any, terminal: str, task_ids: list[str], told: bool) -> None:
    """Records the action; a failure only warns, since the message itself went out."""
    if not task_ids:
        return
    try:
        marks = with_marks(current_marks(board, terminal), task_ids, told, int(time.time() * 1000))
        result = hc(board, ["label", terminal, f"{ACTED_LABEL}={json.dumps(marks, separators=(',', ':'))}"], timeout=10)
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip() or f"hc label {terminal} failed")
    except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as error:
        print(f"hb: couldn't record this on the board's reminders ({error}); it may remind you of {', '.join(task_ids)} again")
