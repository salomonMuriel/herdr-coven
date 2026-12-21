"""Prints the tool call a Claude Code session waits on, from its transcript: the tool, its
description and its whole input, so a coordinator sees a permission prompt without its screen.

  pending_call.py <cwd> <session id>

A call is pending while it has neither a tool_result nor a call-started entry. Exits 3 when
the session's last tool calls all ran, or there is no transcript.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Iterable, Optional

from last_shift import PROJECTS, transcript_folder

TAIL_BYTES = 3_000_000
INPUT_CHARS = 6000
NOTHING_PENDING = 3


def find_transcript(cwd: str, session_id: str) -> Optional[Path]:
    named = transcript_folder(cwd) / f"{session_id}.jsonl"
    if named.exists():
        return named
    return next(PROJECTS.glob(f"*/{session_id}.jsonl"), None)


def tail_lines(path: Path) -> list[str]:
    with path.open("rb") as handle:
        handle.seek(0, 2)
        handle.seek(max(0, handle.tell() - TAIL_BYTES))
        return handle.read().decode("utf-8", errors="replace").splitlines()


def entries(lines: Iterable[str]) -> Iterable[dict]:
    for line in lines:
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict) and not entry.get("isSidechain"):
            yield entry


def blocks(entry: dict, kind: str) -> list[dict]:
    content = (entry.get("message") or {}).get("content")
    return [b for b in content if isinstance(b, dict) and b.get("type") == kind] if isinstance(content, list) else []


def pending_calls(lines: Iterable[str]) -> list[dict]:
    """The latest assistant message's tool calls that haven't run yet, in order."""
    calls: list[dict] = []
    message_id = None
    finished: set[str] = set()
    for entry in entries(lines):
        if entry.get("type") == "call-started" and entry.get("toolUseId"):
            finished.add(entry["toolUseId"])
        for result in blocks(entry, "tool_result") if entry.get("type") == "user" else []:
            finished.add(result.get("tool_use_id"))
        uses = blocks(entry, "tool_use") if entry.get("type") == "assistant" else []
        if not uses:
            continue
        this_message = (entry.get("message") or {}).get("id")
        if this_message != message_id:
            calls, message_id = [], this_message
        calls.extend(uses)
    return [call for call in calls if call.get("id") not in finished]


def input_text(call: dict) -> str:
    data = dict(call.get("input") or {})
    data.pop("description", None)
    command = data.pop("command", None) if call.get("name") == "Bash" else None
    if not isinstance(command, str):
        return json.dumps(data, indent=2, ensure_ascii=False)
    options = f"\nOptions: {json.dumps(data, ensure_ascii=False)}" if data else ""
    return f"{command}{options}"


def clipped(text: str, transcript: Path) -> str:
    if len(text) <= INPUT_CHARS:
        return text
    return f"{text[:INPUT_CHARS]}\n… {len(text) - INPUT_CHARS} more characters; the whole call is in {transcript}"


def render(call: dict, transcript: Path) -> str:
    description = (call.get("input") or {}).get("description")
    lines = [f"Tool: {call.get('name') or 'unknown'}"]
    if isinstance(description, str) and description.strip():
        lines.append(f"Description: {description.strip()}")
    lines.append(f"Input:\n{clipped(input_text(call), transcript)}")
    return "\n".join(lines)


def main(argv: list[str]) -> None:
    if len(argv) != 2:
        sys.exit(__doc__.strip())
    transcript = find_transcript(argv[0], argv[1])
    calls = pending_calls(tail_lines(transcript)) if transcript else []
    if not calls:
        sys.exit(NOTHING_PENDING)
    print("\n\n".join(render(call, transcript) for call in calls))


if __name__ == "__main__":
    main(sys.argv[1:])
