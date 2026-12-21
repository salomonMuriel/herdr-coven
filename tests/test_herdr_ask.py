"""Run with: python3 -m unittest tests/test_herdr_ask.py"""
import importlib.machinery
import importlib.util
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "bin" / "herdr-ask"
loader = importlib.machinery.SourceFileLoader("herdr_ask", str(SCRIPT))
spec = importlib.util.spec_from_loader("herdr_ask", loader)
herdr_ask = importlib.util.module_from_spec(spec)
loader.exec_module(herdr_ask)


class TypedByPerson(unittest.TestCase):
    def test_a_plain_prompt_is_the_persons(self):
        self.assertTrue(herdr_ask.typed_by_person("ship it"))

    def test_machine_messages_are_not(self):
        for prompt in (
            "[board] Still open: plan waiting",
            "[coordinator] approved",
            '<hc from="t4s">[coordinator] One more fix</hc>',
            "<hc>t61 r612-probe exited (exit 0). Read: hc read t61</hc>",
            "<task-notification><task-id>b1</task-id></task-notification>",
        ):
            self.assertFalse(herdr_ask.typed_by_person(prompt), prompt)

    def test_a_pasted_hc_note_is_not(self):
        self.assertFalse(herdr_ask.typed_by_person("<pasted_content>\n<hc>t60 exited</hc>"))

    def test_an_empty_prompt_is_not(self):
        self.assertFalse(herdr_ask.typed_by_person("  \n"))


if __name__ == "__main__":
    unittest.main()
