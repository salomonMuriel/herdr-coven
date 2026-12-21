"""Run with: python3 -m unittest tests/test_hb_tell.py"""
import io
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bin"))
import hb_workers  # noqa: E402

COORDINATOR = {"project_id": "p"}


class Failed(Exception):
    pass


class FakeBoard:
    def sql(self, query, params):
        return [{"title": "Build it", "tab": "desk/tab9", "status": "doing"}]

    def fail(self, message):
        raise Failed(message)


def completed(code=0, stderr=""):
    return subprocess.CompletedProcess([], code, stdout="", stderr=stderr)


class Tell(unittest.TestCase):
    def tell(self, statuses, send_code=0):
        """statuses: the agent's status at each hc ls; returns (delivered, output, hc calls)."""
        calls = []
        listings = iter(statuses)

        def fake_hc(board, args, timeout=20):
            calls.append(args)
            return completed(send_code, "terminal is blocked") if args[0] == "send" else completed()

        def fake_terminals(board):
            return {"tab9": {"address": "desk/t7", "status": next(listings)}}

        output = io.StringIO()
        with mock.patch.object(hb_workers, "hc", fake_hc), mock.patch.object(hb_workers, "agent_terminals", fake_terminals), \
                redirect_stdout(output):
            delivered = hb_workers.tell(FakeBoard(), COORDINATOR, ["abc", "[coordinator]", "fix", "the", "test"])
        return delivered, output.getvalue(), calls

    def test_working_agent_gets_it_queued(self):
        delivered, output, calls = self.tell(["working"])
        self.assertTrue(delivered)
        self.assertIn("queued until its next step", output)
        self.assertEqual(calls, [["send", "desk/t7", "[coordinator] fix the test"]])

    def test_idle_agent_gets_it_now(self):
        delivered, output, _ = self.tell(["idle"])
        self.assertTrue(delivered)
        self.assertNotIn("queued", output)

    def test_blocked_agent_gets_it_held(self):
        delivered, output, calls = self.tell(["blocked"])
        self.assertFalse(delivered)
        self.assertIn("held", output)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][:2], ["label", "desk/t7"])
        key, text = calls[0][2].split("=", 1)
        self.assertTrue(key.startswith(hb_workers.HELD_PREFIX))
        self.assertEqual(text, "[coordinator] fix the test")

    def test_agent_blocking_during_the_send_gets_it_held(self):
        delivered, _, calls = self.tell(["working", "blocked"], send_code=1)
        self.assertFalse(delivered)
        self.assertEqual([c[0] for c in calls], ["send", "label"])

    def test_a_failed_send_to_a_free_agent_fails(self):
        with self.assertRaises(Failed):
            self.tell(["working", "working"], send_code=1)


if __name__ == "__main__":
    unittest.main()
