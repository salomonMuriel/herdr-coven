"""Run with: python3 -m unittest discover -s mods/projects/agent"""
import json
import os
import tempfile
import time
import unittest
from unittest import mock

import guard_neon
from run_guard import decide

WORKTREE = os.path.join(os.path.expanduser("~"), "git", "guard-test-project", ".claude", "worktrees", "feature")
PRODUCTION = "ep-prod-fog-123456.c-2.us-east-1.aws.neon.tech"
DEV = "ep-dev-lake-654321-pooler.c-2.us-east-1.aws.neon.tech"
ENDPOINTS = {"ep-prod-fog-123456": True, "ep-dev-lake-654321": False}


def worker(command, cwd=WORKTREE, coordinator=False):
    return decide({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": cwd}, coordinator=coordinator)


def branch(default=False, protected=False):
    return json.dumps({"id": "br-x", "name": "x", "default": default, "protected": protected})


class BranchDeletes(unittest.TestCase):
    def delete(self, answer, command="neonctl branches delete feature-x --project-id p1"):
        with mock.patch.object(guard_neon, "run_neonctl", **answer) as neonctl:
            return worker(command), worker(command, cwd=WORKTREE, coordinator=True), neonctl

    def test_dev_branch_passes(self):
        as_worker, as_coordinator, neonctl = self.delete({"return_value": branch()})
        self.assertEqual(as_worker[0], "allow", as_worker[1])
        self.assertEqual(as_coordinator[0], "allow", as_coordinator[1])
        self.assertEqual(neonctl.call_args[0][0], ["branches", "get", "feature-x", "--project-id", "p1", "-o", "json"])

    def test_default_and_protected_refused(self):
        for answer in (branch(default=True), branch(protected=True)):
            for outcome in self.delete({"return_value": answer})[:2]:
                self.assertEqual(outcome[0], "deny")
                self.assertIn("production", outcome[1])

    def test_failed_check_refused(self):
        for answer in ({"side_effect": RuntimeError("no auth")}, {"return_value": "not json"}, {"return_value": "{}"}):
            outcome = self.delete(answer)[0]
            self.assertEqual(outcome[0], "deny")
            self.assertIn("Couldn't check", outcome[1])

    def test_reset_and_restore_follow_the_same_check(self):
        for command in ("neonctl branches reset main --parent", "neonctl branches restore main ^parent"):
            self.assertEqual(self.delete({"return_value": branch(default=True)}, command)[0][0], "deny", command)
            self.assertEqual(self.delete({"return_value": branch()}, command)[0][0], "allow", command)
        self.assertEqual(self.delete({"return_value": branch()}, "neonctl branches set-default dev")[0][0], "deny")

    def test_alias_and_other_deletes(self):
        outcome = self.delete({"return_value": branch()}, "neon branch delete br-x")[0]
        self.assertEqual(outcome[0], "allow", outcome[1])
        for command in ("neonctl projects delete p1", "neonctl databases delete db --branch x", "neonctl roles delete r"):
            self.assertEqual(self.delete({"return_value": branch()}, command)[0][0], "deny", command)


class Drizzle(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        patcher = mock.patch.object(guard_neon, "CACHE", os.path.join(folder.name, "cache.json"))
        patcher.start()
        self.addCleanup(patcher.stop)
        environment = mock.patch.dict(os.environ, {}, clear=False)
        environment.start()
        self.addCleanup(environment.stop)
        for key in [k for k in os.environ if guard_neon.URL_NAME.search(k)]:
            del os.environ[key]

    def push(self, url, fetched=None):
        fetch = {"return_value": ENDPOINTS} if fetched is None else fetched
        with mock.patch.object(guard_neon, "fetch_endpoints", **fetch):
            return worker(f"DATABASE_URL='postgresql://u:pw@{url}/db' pnpm drizzle-kit push")

    def test_localhost_passes_without_a_lookup(self):
        outcome = self.push("localhost:5432", {"side_effect": AssertionError("no lookup")})
        self.assertEqual(outcome[0], "allow", outcome[1])

    def test_dev_branch_passes(self):
        outcome = self.push(DEV)
        self.assertEqual(outcome[0], "allow", outcome[1])

    def test_production_refused(self):
        outcome = self.push(PRODUCTION)
        self.assertEqual(outcome[0], "deny")
        self.assertIn("production Neon branch", outcome[1])

    def test_unknown_or_failed_lookup_refused(self):
        self.assertEqual(self.push(DEV, {"side_effect": OSError("offline")})[0], "deny")
        self.assertEqual(self.push("ep-other-x-1.us-east-1.aws.neon.tech")[0], "deny")
        self.assertEqual(self.push("db.example.com")[0], "deny")

    def test_no_url_refused(self):
        with mock.patch.object(guard_neon, "fetch_endpoints", return_value=ENDPOINTS):
            outcome = worker("pnpm drizzle-kit migrate", cwd=self.folder)
        self.assertEqual(outcome[0], "deny")
        self.assertIn("no DATABASE_URL", outcome[1])

    def test_reads_env_files_in_its_folder(self):
        with open(os.path.join(self.folder, ".env.local"), "w") as handle:
            handle.write(f"DATABASE_URL=\"postgresql://u:pw@{PRODUCTION}/db\"\n")
        with mock.patch.object(guard_neon, "fetch_endpoints", return_value=ENDPOINTS):
            self.assertEqual(worker("pnpm drizzle-kit push", cwd=self.folder)[0], "deny")
            self.assertEqual(worker(f"cd {self.folder} && npx drizzle-kit push")[0], "deny")

    def test_urls_named_in_the_call_are_checked(self):
        with mock.patch.object(guard_neon, "fetch_endpoints", return_value=ENDPOINTS):
            for command in (f"DATABASE_URL=postgres://localhost/x pnpm drizzle-kit push --url postgresql://u@{PRODUCTION}/db",
                            f"bash -c \"DATABASE_URL=postgresql://u@{PRODUCTION}/db drizzle-kit push\"",
                            "drizzle-kit --config drizzle.prod.ts push", "drizzle-kit push:pg"):
                self.assertEqual(worker(command, cwd=self.folder)[0], "deny", command)
            with open(os.path.join(self.folder, ".env.production"), "w") as handle:
                handle.write(f"DATABASE_URL=postgresql://u@{PRODUCTION}/db\n")
            for command in (f"source .env.production && drizzle-kit push", "dotenv -e .env.production -- drizzle-kit migrate",
                            f"pnpm -C {self.folder} exec drizzle-kit push"):
                self.assertEqual(worker(command, cwd=self.folder)[0], "deny", command)

    def test_a_local_url_set_in_the_call_wins_over_env_files(self):
        with open(os.path.join(self.folder, ".env"), "w") as handle:
            handle.write(f"DATABASE_URL=postgresql://u@{PRODUCTION}/db\n")
        outcome = worker("DATABASE_URL=postgres://localhost/x drizzle-kit push", cwd=self.folder)
        self.assertEqual(outcome[0], "allow", outcome[1])

    def test_remote_drizzle_refused(self):
        self.assertIn("another machine", worker("ssh vps npx drizzle-kit migrate", cwd=self.folder)[1])

    def test_a_new_endpoint_refetches_the_cache(self):
        with open(guard_neon.CACHE, "w") as handle:
            json.dump({"at": time.time(), "endpoints": {"ep-prod-fog-123456": True}}, handle)
        with mock.patch.object(guard_neon, "fetch_endpoints", return_value=ENDPOINTS) as fetch:
            outcome = worker(f"DATABASE_URL=postgresql://u@{DEV}/db drizzle-kit push")
        self.assertEqual(outcome[0], "allow", outcome[1])
        self.assertEqual(fetch.call_count, 1)

    def test_lookups_are_cached(self):
        with mock.patch.object(guard_neon, "fetch_endpoints", return_value=ENDPOINTS) as fetch:
            worker(f"DATABASE_URL=postgresql://u@{DEV}/db drizzle-kit push")
            worker(f"DATABASE_URL=postgresql://u@{DEV}/db drizzle-kit push")
        self.assertEqual(fetch.call_count, 1)


if __name__ == "__main__":
    unittest.main()
