"""A Claude Code agent's conversation, read from its transcript, for the page's chat view.

bin/herdr-resume labels each Claude Code terminal herdr.claude-session=<id>; the transcript is
~/.claude/projects/<cwd with every non-alphanumeric character as '-'>/<id>.jsonl on its machine.
"""

import json
import re
import shlex
from typing import Any

from herdr_hub.remote import HcError, Remote

Record = dict[str, Any]

SESSION_LABEL = "herdr.claude-session"
TAIL_BYTES = 3_000_000
MAX_ITEMS = 80
TEXT_CHARS = 8_000
TOOL_CHARS = 160
# Lines Claude Code adds to a prompt that the person didn't write.
SYSTEM_TEXT = re.compile(r"^<(system-reminder|command-|local-command-|task-notification)", re.IGNORECASE)


def transcript_path(cwd: str, session: str) -> str:
    folder = re.sub(r"[^A-Za-z0-9]", "-", cwd)
    return f"~/.claude/projects/{folder}/{session}.jsonl"


def clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else f"{text[:limit]}…"


def tool_summary(block: Record) -> str:
    data = block.get("input") or {}
    for key in ("command", "file_path", "pattern", "url", "query", "description", "prompt"):
        if isinstance(data.get(key), str) and data[key].strip():
            return clip(data[key].strip().split("\n")[0], TOOL_CHARS)
    return ""


def user_items(content: Any) -> list[Record]:
    if isinstance(content, str):
        text = content.strip()
        return [] if not text or SYSTEM_TEXT.match(text) else [{"role": "user", "text": clip(text, TEXT_CHARS)}]
    items = []
    for block in content if isinstance(content, list) else []:
        text = (block.get("text") or "").strip() if block.get("type") == "text" else ""
        if text and not SYSTEM_TEXT.match(text):
            items.append({"role": "user", "text": clip(text, TEXT_CHARS)})
    return items


def assistant_items(content: Any) -> list[Record]:
    items = []
    for block in content if isinstance(content, list) else []:
        kind = block.get("type")
        if kind == "text" and (block.get("text") or "").strip():
            items.append({"role": "assistant", "text": clip(block["text"].strip(), TEXT_CHARS)})
        elif kind == "tool_use":
            items.append({"role": "tool", "name": block.get("name") or "tool", "text": tool_summary(block)})
    return items


def parse_transcript(text: str, limit: int = MAX_ITEMS) -> list[Record]:
    """The conversation's last `limit` messages and tool calls, oldest first. The first line may
    be cut by the tail, and lines that aren't JSON are skipped."""
    items: list[Record] = []
    for line in text.splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if not isinstance(entry, dict) or entry.get("isSidechain") or entry.get("isMeta"):
            continue
        message = entry.get("message") or {}
        if entry.get("type") == "user":
            items.extend(user_items(message.get("content")))
        elif entry.get("type") == "assistant":
            items.extend(assistant_items(message.get("content")))
    return items[-limit:]


async def read_transcript(remote: Remote, record: Record) -> list[Record] | None:
    """None when the terminal has no Claude Code session label or its transcript can't be read."""
    session = ((record.get("labels") or {}).get(SESSION_LABEL) or "").strip()
    cwd = (record.get("foreground") or {}).get("cwd") or record.get("cwd")
    if not session or not cwd or not re.fullmatch(r"[A-Za-z0-9-]+", session):
        return None
    path = transcript_path(cwd, session)
    # ~ stays unquoted so the remote shell expands it.
    command = f"tail -c {TAIL_BYTES} {path[:2]}{shlex.quote(path[2:])}"
    try:
        result = await remote.shell(record["machine"], command, timeout=20)
    except HcError:
        return None
    return parse_transcript(result.stdout) if result.code == 0 else None
