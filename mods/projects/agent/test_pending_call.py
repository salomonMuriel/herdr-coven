"""Run with: python3 -m unittest discover -s mods/projects/agent"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pending_call


def assistant(message_id, *uses):
    content = [{"type": "tool_use", "id": use_id, "name": name, "input": data} for use_id, name, data in uses]
    return {"type": "assistant", "message": {"id": message_id, "role": "assistant", "content": content}}


def result(use_id):
    return {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": use_id, "content": "ok"}]}}


QUEUED = {"type": "queue-operation", "operation": "enqueue", "content": "<hc from=\"t4t\">[coordinator] a long message</hc>"}
BASH = ("u2", "Bash", {"command": "bin/graph POST adsets \\\n  --form-string 'status=PAUSED'", "description": "Create both ad sets"})


def lines(*items):
    return [json.dumps(item) for item in items]


class PendingCalls(unittest.TestCase):
    def test_call_after_a_queued_message(self):
        transcript = lines(assistant("m1", ("u1", "Bash", {"command": "ls"})), result("u1"), QUEUED, assistant("m2", BASH))
        calls = pending_call.pending_calls(transcript)
        self.assertEqual([c["id"] for c in calls], ["u2"])
        text = pending_call.render(calls[0], Path("/t.jsonl"))
        self.assertIn("Tool: Bash", text)
        self.assertIn("Description: Create both ad sets", text)
        self.assertIn("--form-string 'status=PAUSED'", text)

    def test_started_or_answered_calls_are_not_pending(self):
        started = {"type": "call-started", "toolUseId": "u2", "name": "Bash"}
        self.assertEqual(pending_call.pending_calls(lines(assistant("m2", BASH), started)), [])
        self.assertEqual(pending_call.pending_calls(lines(assistant("m2", BASH), result("u2"))), [])

    def test_only_the_latest_message_counts(self):
        old = assistant("m1", ("u1", "Bash", {"command": "never answered"}))
        parallel = [assistant("m2", ("u2", "Read", {"file_path": "/a"})), assistant("m2", ("u3", "Write", {"file_path": "/b", "content": "x"}))]
        calls = pending_call.pending_calls(lines(old, *parallel, result("u2")))
        self.assertEqual([c["id"] for c in calls], ["u3"])
        self.assertIn('"file_path": "/b"', pending_call.render(calls[0], Path("/t.jsonl")))

    def test_long_input_is_cut_with_a_pointer(self):
        call = {"id": "u", "name": "Write", "input": {"file_path": "/x", "content": "y" * 10000}}
        text = pending_call.render(call, Path("/t.jsonl"))
        self.assertIn("more characters; the whole call is in /t.jsonl", text)
        self.assertLess(len(text), pending_call.INPUT_CHARS + 200)

    def test_finds_the_transcript_and_exits_3_without_one(self):
        with tempfile.TemporaryDirectory() as folder:
            projects = Path(folder)
            (projects / "-work-x").mkdir()
            (projects / "-work-x" / "s1.jsonl").write_text("\n".join(lines(assistant("m", BASH))))
            with mock.patch.object(pending_call, "PROJECTS", projects), \
                    mock.patch.object(pending_call, "transcript_folder", lambda cwd: projects / "-moved"):
                self.assertEqual(pending_call.find_transcript("/work/x", "s1"), projects / "-work-x" / "s1.jsonl")
                with self.assertRaises(SystemExit) as exit:
                    pending_call.main(["/work/x", "missing"])
                self.assertEqual(exit.exception.code, pending_call.NOTHING_PENDING)


if __name__ == "__main__":
    unittest.main()
