"""Writes a coordinator's previous shift as dialogue: the person's typed messages and the
coordinator's replies, without tool calls, board prompts or system text.

  last_shift.py <notes folder> [<session id>] [--since <epoch ms>]

Reads ~/.claude/projects/<notes folder as Claude Code names it>/<session id>.jsonl, or the
newest transcript there when that session has none, and writes ~/.cache/herdr-coven/last-shift/<notes folder name>.md.
--since is when the previous shift was last seen: a transcript last written before it belongs to
an older shift and is never read. With no transcript to read it removes that file and exits 3, so
a new shift never reads an older shift's dialogue.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Iterable, Iterator, Optional

PROJECTS = Path.home() / ".claude/projects"
OUT_DIR = Path.home() / ".cache/herdr-coven/last-shift"
CONFIG = Path.home() / ".config/herdr-board/config.json"
DEFAULT_PERSON = "You"
COORDINATOR = "Coordinator"
# Messages other programs typed into the terminal: the window, the watch timer, other agents.
FOREIGN_PREFIXES = ("[board]", "[watch]", "[coordinator]", "<hc from=")
# Claude Code's own lines that arrive as user messages.
SYSTEM_PREFIXES = ("<command-", "<local-command-", "<bash-", "<task-notification")
BRIEF_START = re.compile(r"^You coordinate .+?\. You never write code\.")
SYSTEM_REMINDER = re.compile(r"<system-reminder>.*?</system-reminder>", re.S)
PASTED = re.compile(r"<pasted_content[^>]*>(.*?)</pasted_content[^>]*>", re.S)
BLANK_RUN = re.compile(r"\n{3,}")
# Clock drift between the machine that wrote the transcript and the clock --since came from.
CLOCK_SLACK_S = 60
NO_TRANSCRIPT = 3


def transcript_folder(notes_folder: str) -> Path:
    return PROJECTS / re.sub(r"[^A-Za-z0-9]", "-", notes_folder.rstrip("/"))


def find_transcript(notes_folder: str, session_id: Optional[str], since_ms: int = 0) -> Optional[Path]:
    folder = transcript_folder(notes_folder)
    earliest = since_ms / 1000 - CLOCK_SLACK_S if since_ms else 0
    transcripts = [p for p in folder.glob("*.jsonl") if p.stat().st_mtime >= earliest]
    named = [p for p in transcripts if p.stem == session_id]
    if named:
        return named[0]
    return max(transcripts, key=lambda p: p.stat().st_mtime, default=None)


def drop_pasted_prompts(text: str) -> str:
    def keep(match: re.Match) -> str:
        return "" if match.group(1).lstrip().startswith(FOREIGN_PREFIXES) else match.group(0)
    return BLANK_RUN.sub("\n\n", PASTED.sub(keep, text))


def text_of(content: object) -> Optional[str]:
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return None
    if any(block.get("type") == "tool_result" for block in content):
        return None
    return "\n\n".join(block["text"] for block in content if block.get("type") == "text")


def person_text(entry: dict) -> Optional[str]:
    if entry.get("isMeta") or entry.get("isCompactSummary"):
        return None
    origin = entry.get("origin")
    if origin is not None and origin.get("kind") != "human":
        return None
    text = text_of(entry.get("message", {}).get("content"))
    if not text:
        return None
    text = drop_pasted_prompts(SYSTEM_REMINDER.sub("", text)).strip()
    if not text or text.startswith(SYSTEM_PREFIXES + FOREIGN_PREFIXES) or BRIEF_START.match(text):
        return None
    return text


def coordinator_text(entry: dict) -> Optional[str]:
    if entry.get("isApiErrorMessage"):
        return None
    content = entry.get("message", {}).get("content")
    if not isinstance(content, list):
        return None
    text = "\n\n".join(block["text"] for block in content if block.get("type") == "text").strip()
    return text or None


def person_name() -> str:
    """`person` in the board config: how the dialogue names the person."""
    try:
        return json.loads(CONFIG.read_text()).get("person") or DEFAULT_PERSON
    except (OSError, ValueError, AttributeError):
        return DEFAULT_PERSON


def turns(lines: Iterable[str], person: str = DEFAULT_PERSON) -> Iterator[tuple[str, str]]:
    for line in lines:
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if not isinstance(entry, dict) or entry.get("isSidechain"):
            continue
        if entry.get("type") == "user":
            text = person_text(entry)
            if text:
                yield person, text
        elif entry.get("type") == "assistant":
            text = coordinator_text(entry)
            if text:
                yield COORDINATOR, text


# A turn's reply comes in pieces between tool calls; each speaker's run reads as one message.
def dialogue(lines: Iterable[str], person: str = DEFAULT_PERSON) -> list[tuple[str, str]]:
    merged: list[tuple[str, str]] = []
    for speaker, text in turns(lines, person):
        if merged and merged[-1][0] == speaker:
            merged[-1] = (speaker, f"{merged[-1][1]}\n\n{text}")
        else:
            merged.append((speaker, text))
    return merged


def render(session_id: str, messages: list[tuple[str, str]]) -> str:
    parts = [f"# Previous shift ({session_id})"]
    parts += [f"**{speaker}:**\n\n{text}" for speaker, text in messages]
    return "\n\n".join(parts) + "\n"


def arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="last_shift.py")
    parser.add_argument("notes_folder")
    parser.add_argument("session_id", nargs="?")
    parser.add_argument("--since", type=int, default=0, help="epoch ms")
    return parser.parse_args()


def main() -> None:
    args = arguments()
    out = OUT_DIR / f"{Path(args.notes_folder.rstrip('/')).name}.md"
    transcript = find_transcript(args.notes_folder, args.session_id, args.since)
    if not transcript:
        out.unlink(missing_ok=True)
        sys.exit(NO_TRANSCRIPT)
    with transcript.open(encoding="utf-8", errors="replace") as lines:
        messages = dialogue(lines, person_name())
    out.parent.mkdir(parents=True, exist_ok=True)
    temporary = out.with_suffix(".md.tmp")
    temporary.write_text(render(transcript.stem, messages), encoding="utf-8")
    temporary.replace(out)


if __name__ == "__main__":
    main()
