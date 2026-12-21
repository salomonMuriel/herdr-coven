import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bin"))
sys.path.insert(0, str(ROOT / "scripts"))

from publish_lib import scan, terms  # noqa: E402

# The samples are put together at run time, so this file passes the scan it tests.
AT, TS, IP = "@", ".ts" + ".net", "100" + ".101.2.3"
CONFIG = {
    "machines": {"Jos-Laptop.local": "jolap", "bigbox": "bigbox"},
    "hosts": {"bigbox": {"ssh": f"jo{AT}{IP}"}, "jolap": {"ssh": f"jsmith{AT}jolap"}},
    "hub": {"machine": "rasp", "ssh": f"jo{AT}rasp", "host": f"rasp.otter-lynx{TS}"},
    "board": {"host": f"rasp.otter-lynx{TS}:8097", "url": f"postgresql://herdr:x{AT}rasp/herdr"},
    "person": "Jöse Pérez",
}
ALLOWED = {"herdr", "github.com/jsmith/herdr-coven"}


def kinds(text: str, extra_terms: set[str] = frozenset()) -> list[str]:
    names = scan.term_pattern(terms.config_terms(CONFIG) | set(extra_terms))
    return [hit.kind for hit in scan.scan_text("f", text, names, ALLOWED)]


class ScanTest(unittest.TestCase):
    def test_config_names_hosts_and_the_person_are_found(self):
        for text in ("ssh bigbox", "runs on jolap", "Jos-Laptop", "jsmith did it", "the rasp box", "otter-lynx",
                     "Jose wrote this", "perez"):
            self.assertIn("name", kinds(text), text)

    def test_names_inside_longer_words_pass(self):
        self.assertEqual(kinds("bigboxes and jolapping"), [])

    def test_project_names_from_the_board_are_found(self):
        self.assertEqual(kinds("the Acme Site project", {"Acme Site"}), ["name"])

    def test_emails_tailnet_addresses_homes_and_secrets(self):
        self.assertEqual(kinds(f"mail jo{AT}acme.io"), ["email"])
        self.assertEqual(kinds(f"ssh {IP}"), ["tailnet address"])
        self.assertEqual(kinds("cd /home/" + "jdoe/git"), ["home folder"])
        self.assertEqual(kinds(f"https://box.bright-heron{TS}:8096"), ["tailnet name"])
        self.assertEqual(kinds("token ghp_" + "a" * 36), ["GitHub token"])
        self.assertEqual(kinds("-----BEGIN OPENSSH " + "PRIVATE KEY-----"), ["private key"])
        self.assertEqual(kinds(f"postgresql://herdr:s3cr3tlongpass{AT}db.example.com/herdr"), ["connection string with a password"])

    def test_examples_and_placeholders_pass(self):
        for text in ("you@example.com", "noreply@anthropic.com", "/home/someone/git", "pi.your-tailnet.ts.net",
                     "postgresql://herdr:<password>@host/herdr", "postgresql://postgres:pw@127.0.0.1:55432/herdr",
                     "git clone https://github.com/jsmith/herdr-coven.git", "herdr runs here"):
            self.assertEqual(kinds(text), [], text)

    def test_file_names_are_scanned_too(self):
        names = scan.term_pattern({"bigbox"})
        hits = scan.scan_text("notes/bigbox.md", "nothing here", names, set())
        self.assertEqual([(h.line, h.kind) for h in hits], [(0, "name")])


class TermsTest(unittest.TestCase):
    def test_host_names_split_users_hosts_and_tailnets(self):
        self.assertEqual(terms.host_names(f"jo{AT}rasp.otter-lynx{TS}:8097"), {"jo", f"rasp.otter-lynx{TS}", "rasp", "otter-lynx"})
        self.assertEqual(terms.host_names(f"jo{AT}{IP}"), {"jo"})


if __name__ == "__main__":
    unittest.main()
