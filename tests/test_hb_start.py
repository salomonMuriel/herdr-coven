"""Run with: python3 -m unittest tests/test_hb_start.py"""
import io
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bin"))
import hb_coordinator  # noqa: E402

COORDINATOR = {"project_id": "p", "machine": "desk"}


class Failed(Exception):
    pass


class FakeBoard:
    machine = "desk"

    def __init__(self):
        self.writes = []

    def sql(self, query, params):
        if "from tasks" in query:
            return [{"id": "t1", "title": "Build it", "status": "todo", "subproject_id": "r", "tab": None}]
        return []

    def write(self, queries, actor="agent"):
        self.writes.extend(queries)
        return []

    def fail(self, message):
        raise Failed(message)

    def new_id(self):
        return "run1"

    def nudge(self):
        pass


class Start(unittest.TestCase):
    def start(self, args):
        board = FakeBoard()
        with mock.patch.object(hb_coordinator, "pick_machine", return_value="desk"), \
                mock.patch.object(hb_coordinator, "slot_line", return_value=""), \
                redirect_stdout(io.StringIO()) as out:
            hb_coordinator.start_tasks(board, COORDINATOR, args)
        (query, params), = board.writes
        self.assertIn("model", query)
        return params, out.getvalue()

    def test_model_goes_on_the_run(self):
        params, out = self.start(["t1", "--model", "opus", "--auto"])
        self.assertEqual(params[-2:], ["auto", "opus"])
        self.assertIn("on opus", out)
        params, _ = self.start(["t1", "--model", "claude-opus-5-5[1m]"])
        self.assertEqual(params[-1], "claude-opus-5-5[1m]")

    def test_without_the_flag_the_machine_default(self):
        params, out = self.start(["t1"])
        self.assertIsNone(params[-1])
        self.assertNotIn(" on ", out.split(":")[0].replace("Starting on", ""))

    def test_a_bad_model_name_fails(self):
        for bad in ("opus; rm -rf ~", "--auto", "-x", ""):
            with self.assertRaises(Failed):
                self.start(["t1", "--model", bad])


if __name__ == "__main__":
    unittest.main()
