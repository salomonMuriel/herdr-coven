"""hb rotate: a coordinator ends its shift once now.md holds what is in flight.

The window's coordinator watch (mods/projects/coordinator-rotate.js) sees the label this sets,
waits for the turn to end, then sends /clear and the coordinator brief in the same terminal.
"""

from __future__ import annotations

import json
import re
import subprocess
import time
import unicodedata
from pathlib import Path
from typing import Any

import herdr_config
from hb_workers import hc

# Mirrors ROTATE_LABEL in mods/projects/coordinator-labels.js: "<epoch ms>:<session id>", so the
# label stops counting once /clear gives the terminal a new conversation.
ROTATE_LABEL = "herdr.rotate"
# Mirrors SESSION_LABEL in bin/herdr-resume.
SESSION_LABEL = "herdr.claude-session"
# Mirrors DEFAULT_HQ in mods/projects/hq.js.
DEFAULT_HQ = "git/hq"
NOW_FILE = "now.md"
COMMITTED_WITHIN_S = 10 * 60


# Mirrors projectSlug in mods/projects/hq.js.
def project_slug(name: str) -> str:
    plain = "".join(ch for ch in unicodedata.normalize("NFD", name) if not "\u0300" <= ch <= "\u036f")
    return re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")


def hq_root() -> Path:
    return Path.home() / (herdr_config.get("hq") or DEFAULT_HQ)


def notes_folder(project: str, root: Path | None = None) -> Path | None:
    root = root or hq_root()
    slug = project_slug(project)
    folder = root / slug
    if not slug or not (root / ".git").exists() or not folder.is_dir():
        return None
    return folder


def committed_at(folder: Path) -> int | None:
    result = subprocess.run(["git", "-C", str(folder), "log", "-1", "--format=%ct", "--", NOW_FILE],
                            capture_output=True, text=True, timeout=10)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or f"git log in {folder} failed")
    stamp = result.stdout.strip()
    return int(stamp) if stamp else None


# The reason the session can't rotate yet, or None when now.md was committed recently enough.
def refusal(folder: Path | None, now: float) -> str | None:
    if folder is None:
        return (f"there's no hq checkout on this machine ({hq_root()}), so this session has no notes folder or "
                f"{NOW_FILE} for the next one to start from; it can't rotate. Tell the person hq is missing")
    try:
        committed = committed_at(folder)
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
        return f"can't read {NOW_FILE}'s history in {folder}: {error}"
    if committed is None:
        return f"{NOW_FILE} isn't committed in {folder}; write what is in flight there, commit, then run hb rotate"
    minutes = int((now - committed) // 60)
    if now - committed > COMMITTED_WITHIN_S:
        return f"{NOW_FILE} was last committed {minutes} minutes ago; update it with what is in flight, commit, then run hb rotate"
    return None


def session_of(board: Any, terminal: str) -> str:
    info = hc(board, ["get", terminal, "--json"], timeout=10)
    if info.returncode != 0:
        board.fail(f"hc get {terminal} failed: {info.stderr.strip()}")
    return str((json.loads(info.stdout or "{}").get("labels") or {}).get(SESSION_LABEL) or "")


def rotate(board: Any, coordinator: dict[str, Any], terminal: str) -> None:
    now = time.time()
    reason = refusal(notes_folder(coordinator["project"]), now)
    if reason:
        board.fail(reason)
    value = f"{int(now * 1000)}:{session_of(board, terminal)}"
    asked = hc(board, ["label", terminal, f"{ROTATE_LABEL}={value}"], timeout=10)
    if asked.returncode != 0:
        board.fail(f"hc label {terminal} failed: {asked.stderr.strip()}")
    print("The window clears this session and sends your brief again once this turn ends. Stop here.")
