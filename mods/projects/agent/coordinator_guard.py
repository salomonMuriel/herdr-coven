"""The run guard's one rule for a project's coordinator on top of the unattended ones: the board
changes through hb, never through SQL. Everything else that stays with the coordinator's judgement
(it never writes code; code goes to a task) is in its brief.
"""
import json
import os
import re
from urllib.parse import urlsplit

from guard_paths import HOME

BOARD_CONFIG = os.environ.get("HERDR_BOARD_CONFIG") or os.path.join(HOME, ".config", "herdr-board", "config.json")

ASK = ("Pass questions on with hb ask \"<question>\" and stop; the person's answer comes back "
       "to you as a message.")
BOARD_SQL = "Change the board with hb (hb --help lists its commands), not SQL."
BOARD_SQL_TEXT = re.compile(r"\b(insert\s+into|update\s+\w+\s+set|delete\s+from|alter\s+table|create\s+table|drop\s+\w+|truncate)\b", re.IGNORECASE)


def board_markers():
    """Text that marks a call as aimed at the board: its config file, host and connection string."""
    markers = {"herdr-board/config.json", "HERDR_BOARD_CONFIG", BOARD_CONFIG}
    try:
        with open(BOARD_CONFIG) as handle:
            board = json.load(handle).get("board") or {}
    except (OSError, ValueError, AttributeError):
        return markers
    url = board.get("url") if isinstance(board.get("url"), str) else ""
    for value in (board.get("host"), url, urlsplit(url).hostname if url else None):
        if isinstance(value, str) and value:
            markers.add(value)
    return markers


def check_coordinator_bash(command):
    if BOARD_SQL_TEXT.search(command) and any(marker in command for marker in board_markers()):
        return BOARD_SQL
    return None
