"""Run with: python3 -m unittest discover -s mods/projects/agent"""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import last_shift

HUMAN = {"kind": "human"}


def user(content, origin=HUMAN, **extra):
    entry = {"type": "user", "message": {"role": "user", "content": content}, "isSidechain": False, **extra}
    if origin is not None:
        entry["origin"] = origin
    return entry


def assistant(*blocks, **extra):
    return {"type": "assistant", "message": {"role": "assistant", "content": list(blocks)}, "isSidechain": False, **extra}


def text(value):
    return {"type": "text", "text": value}


BOARD_PASTE = '<pasted_content id="82a2">\n[board] Task x finished and waits in Review.\n</pasted_content id="82a2">'
OWN_PASTE = '<pasted_content id="91b0">\nStop hook failed\n</pasted_content id="91b0">'

TRANSCRIPT = [
    {"type": "permission-mode", "permissionMode": "default"},
    user("You coordinate Herdr. You never write code. With me you write specs."),
    assistant({"type": "thinking", "thinking": "Reading the board first."}),
    assistant(text("Board read.")),
    assistant({"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "hb board"}}),
    user([{"type": "tool_result", "tool_use_id": "t1", "content": "five tasks"}]),
    assistant(text("Five tasks in To do.")),
    user("Start the rotation task.", promptSource="typed"),
    user("<system-reminder>Auto mode is on.</system-reminder>\nAnd keep it small.", promptSource="typed"),
    user("[board] Task x finished and waits in Review.", promptSource="typed"),
    user("[watch] Board check. Run `hb board`.", origin=None, promptSource="system", isMeta=True),
    user("<task-notification>\n<task-id>b5q</task-id>\n</task-notification>", origin={"kind": "task-notification"}),
    user("Another Claude session sent a message", origin={"kind": "peer"}, isMeta=True),
    user("Your usage limit has reset.", origin={"kind": "auto-continuation"}, isMeta=True),
    user('<hc from="t4s">[coordinator] The person accepted this task.</hc>'),
    user("\n\n" + BOARD_PASTE, promptSource="typed"),
    user("Look at this:\n\n" + BOARD_PASTE + "\n\n" + OWN_PASTE, promptSource="queued"),
    user("<command-name>/clear</command-name>", origin=None),
    user("<bash-input> git pull</bash-input>", origin=None),
    user("<local-command-stdout>(no content)</local-command-stdout>", origin=None),
    user("Summary of the conversation so far.", isCompactSummary=True),
    user([text("[Image: original 1440x2930]")], origin=None, isMeta=True),
    user("Subagent prompt", isSidechain=True),
    assistant(text("Subagent reply"), isSidechain=True),
    assistant(text("API Error: overloaded"), isApiErrorMessage=True),
    assistant(text("Started it.")),
    "not json",
]

# The person's three kept messages arrive in a row, so they read as one.
EXPECTED = [
    ("Coordinator", "Board read.\n\nFive tasks in To do."),
    ("Ana", "Start the rotation task.\n\nAnd keep it small.\n\nLook at this:\n\n" + OWN_PASTE),
    ("Coordinator", "Started it."),
]


def lines_of(entries):
    return [entry if isinstance(entry, str) else json.dumps(entry) for entry in entries]


class Dialogue(unittest.TestCase):
    def test_keeps_only_the_person_and_the_coordinator_replies(self):
        self.assertEqual(last_shift.dialogue(lines_of(TRANSCRIPT), "Ana"), EXPECTED)

    def test_render_marks_each_speaker(self):
        rendered = last_shift.render("abc", last_shift.dialogue(lines_of(TRANSCRIPT), "Ana"))
        self.assertTrue(rendered.startswith("# Previous shift (abc)\n\n**Coordinator:**\n\nBoard read."))
        self.assertIn("**Ana:**\n\nStart the rotation task.", rendered)
        for dropped in ("[board]", "[watch]", "hb board", "five tasks", "Subagent", "API Error", "Auto mode", "/clear", "You coordinate"):
            self.assertNotIn(dropped, rendered)


class Files(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        root = Path(self.home.name)
        self.projects = root / "projects"
        self.out_dir = root / "last-shift"
        for name, value in (("PROJECTS", self.projects), ("OUT_DIR", self.out_dir)):
            patcher = mock.patch.object(last_shift, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.notes = "/home/someone/git/hq/herdr"
        self.folder = self.projects / "-home-someone-git-hq-herdr"
        self.folder.mkdir(parents=True)

    def write(self, session_id, entries, age_s=0):
        path = self.folder / f"{session_id}.jsonl"
        path.write_text("\n".join(lines_of(entries)) + "\n")
        moment = time.time() - age_s
        os.utime(path, (moment, moment))
        return path

    def run_main(self, *args, code=None):
        with mock.patch.object(sys, "argv", ["last_shift.py", self.notes, *args]):
            if code is None:
                last_shift.main()
            else:
                with self.assertRaises(SystemExit) as exit:
                    last_shift.main()
                self.assertEqual(exit.exception.code, code)
        out = self.out_dir / "herdr.md"
        return out.read_text() if out.exists() else None

    def test_newest_transcript_without_a_session(self):
        self.write("old", [user("old shift")], age_s=60)
        self.write("new", [user("new shift")])
        self.assertIn("new shift", self.run_main())

    def test_named_session_wins_over_newer_ones(self):
        self.write("cleared", [user("the shift that rotated")], age_s=60)
        self.write("fresh", [user("the shift after it")])
        self.assertIn("the shift that rotated", self.run_main("cleared"))

    def test_unknown_session_falls_back_to_the_newest(self):
        self.write("new", [user("new shift")])
        self.assertIn("new shift", self.run_main("missing"))

    def test_no_transcript_removes_a_stale_file(self):
        self.out_dir.mkdir(parents=True)
        (self.out_dir / "herdr.md").write_text("stale")
        self.assertIsNone(self.run_main("missing", code=last_shift.NO_TRANSCRIPT))

    def test_a_transcript_older_than_since_is_never_read(self):
        self.write("older", [user("an older shift")], age_s=3600)
        since = int((time.time() - 600) * 1000)
        self.assertIsNone(self.run_main("--since", str(since), code=last_shift.NO_TRANSCRIPT))
        self.assertIsNone(self.run_main("older", "--since", str(since), code=last_shift.NO_TRANSCRIPT))

    def test_since_allows_for_clock_drift(self):
        self.write("current", [user("the shift")], age_s=30)
        self.assertIn("the shift", self.run_main("--since", str(int(time.time() * 1000))))


SCRIPT = Path(__file__).with_name("last_shift.py")


# Two machines as two homes: the script runs on each the way the window's exec does.
class TwoMachines(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.TemporaryDirectory()
        self.addCleanup(self.root.cleanup)
        self.homes = {name: Path(self.root.name) / name for name in ("laptop", "desktop")}

    def transcript(self, machine, session_id, said, age_s):
        notes = self.homes[machine] / "git/hq/herdr"
        folder = self.homes[machine] / ".claude/projects" / last_shift.transcript_folder(str(notes)).name
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{session_id}.jsonl"
        path.write_text(json.dumps(user(said)) + "\n")
        moment = time.time() - age_s
        os.utime(path, (moment, moment))

    def run_on(self, machine, *args):
        notes = self.homes[machine] / "git/hq/herdr"
        env = {**os.environ, "HOME": str(self.homes[machine])}
        result = subprocess.run([sys.executable, str(SCRIPT), str(notes), *args], env=env, capture_output=True, text=True)
        out = self.homes[machine] / ".cache/herdr-coven/last-shift/herdr.md"
        return result.returncode, out.read_text() if out.exists() else None

    def test_the_previous_shift_is_read_where_it_ran_and_never_from_an_older_one(self):
        self.transcript("laptop", "monday", "Monday's shift on the laptop", age_s=2 * 86400)
        self.transcript("desktop", "today", "today's shift on the desktop", age_s=300)
        since = str(int((time.time() - 3600) * 1000))
        code, dialogue = self.run_on("desktop", "--since", since)
        self.assertEqual(code, 0)
        self.assertIn("today's shift", dialogue)
        self.assertEqual(self.run_on("laptop", "--since", since), (last_shift.NO_TRANSCRIPT, None))


if __name__ == "__main__":
    unittest.main()
