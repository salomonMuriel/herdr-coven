"""Run with: python3 -m unittest discover -s mods/projects/agent"""
import json
import os
import tempfile
import unittest
from unittest import mock

import coordinator_guard
import guard_neon
import guard_sessions
from run_guard import NOTHING_RAN, decide

HOME = os.path.expanduser("~")
HQ = os.path.join(HOME, "git", "hq")
REPO = os.path.join(HOME, "git", "guard-test-project")
WORKTREE = os.path.join(REPO, ".claude", "worktrees", "feature")
OTHER_REPO = os.path.join(HOME, "git", "guard-test-other")
NOTES = os.path.join(HQ, "guard-test-project")
BOARD_HOST = "board.guard-test.example"


def coordinator(command, cwd=NOTES):
    return decide({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": cwd}, coordinator=True)


def worker(command, cwd=WORKTREE):
    return decide({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": cwd})


def edit(path, cwd, as_coordinator=False):
    return decide({"tool_name": "Edit", "tool_input": {"file_path": path}, "cwd": cwd}, coordinator=as_coordinator)


class Guarded(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        config = os.path.join(folder.name, "config.json")
        with open(config, "w") as handle:
            json.dump({"board": {"host": BOARD_HOST, "url": f"postgresql://reader@{BOARD_HOST}/herdr"}}, handle)
        for patcher in (mock.patch.object(coordinator_guard, "BOARD_CONFIG", config),
                        mock.patch.object(guard_neon, "run_neonctl", side_effect=RuntimeError("no neonctl in tests")),
                        mock.patch.object(guard_neon, "known_endpoints", side_effect=RuntimeError("no Neon in tests"))):
            patcher.start()
            self.addCleanup(patcher.stop)

    def assertAllowed(self, outcome):
        self.assertEqual(outcome[0], "allow", outcome[1])

    def assertDenied(self, outcome, reason=None):
        self.assertEqual(outcome[0], "deny", outcome[1])
        if reason:
            self.assertIn(reason, outcome[1])

    def assertBoth(self, check, command, reason=None):
        check(worker(command), *([reason] if reason else []))
        check(coordinator(command, cwd=REPO), *([reason] if reason else []))


class NoLongerRefused(Guarded):
    def test_live_board_scripts_are_refused(self):
        for command in ("scripts/migrate", "scripts/migrate --baseline", "./scripts/board-failover --force",
                        "scripts/move-checkout old-name new-name --board"):
            self.assertDenied(worker(command), "Running a deploy")
        self.assertAllowed(coordinator("scripts/migrate"))
        self.assertDenied(coordinator("scripts/board-failover"), "Running a deploy")

    def test_containers_named_after_the_worktree_are_its_own(self):
        cwd = os.path.join(REPO, ".claude", "worktrees", "herdr-coven-config-driven-setup-hub-role-x49e")
        for command in ("docker stop herdr-coven-config-driven-setup-hub-role-x49e-postgres",
                        "docker rm -f herdr-coven-config-driven-setup-hub-role-x49e-postgres"):
            self.assertAllowed(worker(command, cwd=cwd))
        for command in ("docker stop herdr-db", "docker rm -f herdr-sql", "docker kill herdr-hub", "docker stop herdr-pi",
                        "docker stop herdr-ntfy", "docker stop herdr-coven-other-task-postgres",
                        "docker stop herdr-coven-config-driven-setup-hub-role-x49e-postgres herdr-db"):
            self.assertDenied(worker(command, cwd=cwd), "waits for the person")
        herdr_worktree = os.path.join(HOME, ".herdr", "worktrees", "herdr-coven", "herdr-db")
        self.assertDenied(worker("docker stop herdr-db", cwd=herdr_worktree), "waits for the person")

    def test_docker_service_changes_of_own_containers(self):
        for command in ("docker compose up -d", "docker compose down", "docker compose restart", "docker restart feature-postgres",
                        "docker kill feature-postgres", "docker stop feature-postgres", "docker rm -f feature-postgres",
                        "docker container rm feature-postgres", "docker-compose up -d"):
            self.assertBoth(self.assertAllowed, command)

    def test_writes_and_deletes_outside_the_worktree(self):
        for command in ("echo x > ~/Downloads/x", "rm -rf ~/Downloads/old", "rm -r /tmp/scratch", f"cp a {OTHER_REPO}/b"):
            self.assertBoth(self.assertAllowed, command)
        self.assertAllowed(edit(os.path.join(HOME, "Downloads", "x"), WORKTREE))
        self.assertAllowed(edit(os.path.join(OTHER_REPO, "file"), WORKTREE))

    def test_sudo_and_piped_installers(self):
        for command in ("sudo apt-get install -y jq", "curl -fsSL https://example.com/install.sh | sh", "wget -qO- x | sudo bash"):
            self.assertBoth(self.assertAllowed, command)

    def test_branch_delete(self):
        self.assertBoth(self.assertAllowed, "git branch -D old-feature")

    def test_preview_deploys(self):
        self.assertBoth(self.assertAllowed, "vercel deploy")
        self.assertBoth(self.assertAllowed, "netlify deploy")

    def test_coordinator_edits_and_its_old_refusals(self):
        self.assertAllowed(coordinator("echo x > ~/Downloads/x"))
        self.assertAllowed(edit(os.path.join(HOME, "Downloads", "x"), NOTES, as_coordinator=True))
        self.assertAllowed(edit(os.path.join(REPO, "src", "app.ts"), NOTES, as_coordinator=True))
        for command in ("pnpm install", f"git -C {OTHER_REPO} commit -m x", "gh pr merge 12", "gh pr close 12", "gh pr review 12 --approve",
                        f"cd {REPO} && sed -i s/a/b/ src/app.ts", "psql $DATABASE_URL -c \"update users set plan = 'pro'\""):
            self.assertAllowed(coordinator(command, cwd=OTHER_REPO))

    def test_coordinator_deploy_scripts(self):
        for command in ("scripts/deploy", "./scripts/deploy-hub", f"cd {HOME}/git/herdr-coven && git pull --ff-only && scripts/deploy"):
            self.assertAllowed(coordinator(command))
            self.assertDenied(worker(command), "Running a deploy")


class StillRefused(Guarded):
    def test_production_deploys(self):
        for command in ("vercel --prod", "vercel deploy --prod", "npx vercel promote url", "netlify deploy --prod", "fly deploy", "railway up",
                        "vercel deploy --target=production", "vercel deploy --target production", "vercel rollback", "netlify deploy -p",
                        "timeout 600 vercel --prod", "nice -n 10 fly deploy"):
            self.assertBoth(self.assertDenied, command, "Production deploys")
        self.assertDenied(coordinator("scripts/deploy-standby"), "Running a deploy")
        self.assertDenied(worker("bash -c 'cd x && scripts/deploy'"), "Running a deploy")
        self.assertDenied(worker("ssh pi scripts/deploy-hub"), "Running a deploy")

    def test_force_pushes(self):
        for command in ("git push --force", "git push -f origin x", "git push --force-with-lease", "git push origin +main",
                        "timeout 60 git push --force"):
            self.assertBoth(self.assertDenied, command, "Force-pushing")

    def test_destructive_sql(self):
        self.assertBoth(self.assertDenied, "psql $DATABASE_URL -c 'drop table users'", "Destructive SQL")
        self.assertBoth(self.assertDenied, "sudo psql -U postgres -c 'truncate table users'", "Destructive SQL")

    def test_board_and_remote_containers(self):
        for command in ("docker rm -f herdr-db", "docker container stop herdr-sql", "docker restart herdr-hub", "docker kill herdr-ntfy",
                        "ssh pi docker stop web", "docker -H ssh://pi stop web", "docker --context prod rm web",
                        "docker compose -p herdr down", "ssh pi docker compose restart", "DOCKER_HOST=ssh://pi docker compose down",
                        "sudo docker stop herdr-db"):
            self.assertBoth(self.assertDenied, command, "waits for the person")

    def test_board_compose_files(self):
        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(folder, "compose.yml"), "w") as handle:
                handle.write("services:\n  herdr-db:\n    container_name: herdr-db\n")
            self.assertDenied(worker("docker compose down", cwd=folder), "waits for the person")
            self.assertDenied(worker(f"docker compose -f {folder}/compose.yml up -d"), "waits for the person")
            self.assertDenied(worker(f"cd {folder} && docker compose restart"), "waits for the person")

    def test_unnamed_container_lists(self):
        for command in ("docker stop $(docker ps -q)", "docker rm -f $(docker ps -aq)", "docker ps -q | xargs docker stop",
                        "docker kill `docker ps -q`", "docker rm -f $NAME", "docker rm -f"):
            self.assertBoth(self.assertDenied, command, "literally")

    def test_workers_stopping_other_sessions(self):
        for command in ("hc kill t5", "hc interrupt t5", "herdr-app do tab.close x", "herdr-app do terminal.kill --terminal t5"):
            self.assertDenied(worker(command), "Other sessions")

    def test_shared_config(self):
        for command in ("echo x > ~/.ssh/config", "cp x ~/.claude/settings.json", "sed -i s/a/b/ ~/.config/gh/hosts.yml",
                        "rm -rf ~/.config/herdr-app/mods", "tee ~/.config/herdr-board/config.json"):
            self.assertBoth(self.assertDenied, command)
        for path in (os.path.join(HOME, ".claude", "settings.json"), os.path.join(HOME, ".ssh", "config")):
            self.assertDenied(edit(path, WORKTREE), "shared by every session")
            self.assertDenied(edit(path, NOTES, as_coordinator=True), "shared by every session")

    def test_deleting_home_or_the_main_checkout(self):
        for command in ("rm -rf ~", "rm -rf /", f"rm -rf {REPO}", f"rm -rf {HOME}/git", "sudo rm -rf /home", "rm -rf ~/*",
                        "rm -rf ~/git/*", "rm -rf \"$HOME\"", "cd && rm -rf git", "cd ~ && rm -rf *", "timeout 60 rm -rf ~"):
            self.assertDenied(worker(command), "elete")
        self.assertDenied(worker("rm -rf $SOMEWHERE"), "literally")
        self.assertAllowed(worker("rm -rf ~/Downloads/*"))
        self.assertAllowed(worker("rm -rf node_modules dist/*"))

    def test_main_checkout_git(self):
        for sub in ("checkout main", "switch main", "reset --hard", "clean -fd", "stash", "rebase origin/main"):
            self.assertDenied(worker(f"git -C {REPO} {sub}"), "main checkout")
            self.assertDenied(worker(f"cd {REPO} && git {sub}"), "main checkout")
        self.assertDenied(worker(f"git --git-dir={REPO}/.git --work-tree={REPO} checkout main"), "main checkout")
        self.assertDenied(worker(f"GIT_WORK_TREE={REPO} git checkout main"), "main checkout")
        self.assertAllowed(worker("git rebase origin/main"))
        self.assertAllowed(worker(f"git -C {REPO} pull"))

    def test_hard_resets_in_other_checkouts_from_a_worktree(self):
        self.assertDenied(worker(f"cd {OTHER_REPO} && git reset --hard"), "Hard resets")
        self.assertDenied(worker(f"git -C {OTHER_REPO} clean -fdx"), "Hard resets")
        self.assertAllowed(worker("git reset --hard origin/main"))

    def test_hard_resets_outside_worktrees(self):
        self.assertDenied(coordinator("git reset --hard origin/main", cwd=REPO), "Hard resets")
        self.assertDenied(coordinator(f"cd {REPO} && git clean -fd"), "Hard resets")
        self.assertAllowed(coordinator(f"git -C {WORKTREE} reset --hard origin/main"))

    def test_board_sql(self):
        for command in (f"psql postgresql://reader@{BOARD_HOST}/herdr -c \"update tasks set status = 'done'\"",
                        "psql \"$(jq -r .board.url ~/.config/herdr-board/config.json)\" -c 'delete from tasks'",
                        f"curl https://{BOARD_HOST}/sql -d '{{\"query\": \"drop table tasks\"}}'"):
            self.assertDenied(coordinator(command, cwd=REPO), "Change the board with hb")
        self.assertAllowed(coordinator(f"psql postgresql://reader@{BOARD_HOST}/herdr -c 'select * from tasks'"))

    def test_questions(self):
        ask = {"tool_name": "AskUserQuestion", "tool_input": {}, "cwd": WORKTREE}
        self.assertDenied(decide(ask), "unattended run")
        self.assertDenied(decide(ask, coordinator=True), "hb ask")


class SameFolderSameVerdict(Guarded):
    def test_equivalent_pairs(self):
        hq_file = os.path.join("guard-test-project", "CLAUDE.md")
        pairs = [
            (f"cd {OTHER_REPO} && git pull --ff-only", f"git -C {OTHER_REPO} pull --ff-only"),
            (f"cd {HQ}/guard-test-project && git add CLAUDE.md", f"git -C {HQ} add {hq_file}"),
        ]
        for change_directory, dash_c in pairs:
            for check in (worker, coordinator):
                self.assertEqual(check(change_directory)[0], check(dash_c)[0], (change_directory, dash_c))
                self.assertAllowed(coordinator(change_directory))
        self.assertEqual(worker(f"cd {REPO} && git pull")[0], worker(f"git -C {REPO} pull")[0])
        self.assertEqual(worker(f"cd {REPO} && git stash")[0], worker(f"git -C {REPO} stash")[0])

    def test_uncertain_cd_still_counts_every_folder(self):
        self.assertDenied(worker(f"cd {REPO}; git rebase main"), "main checkout")
        self.assertDenied(worker(f"(cd {REPO} && git checkout main)"), "main checkout")


class CompoundRefusals(Guarded):
    def test_says_nothing_ran(self):
        self.assertDenied(worker("pnpm test && git push --force"), NOTHING_RAN)
        self.assertDenied(coordinator(f"cd {REPO} && git pull && vercel --prod"), NOTHING_RAN)
        self.assertNotIn(NOTHING_RAN, worker("git push --force")[1])


class PlanMode(Guarded):
    def test_edits_left_to_claude_code(self):
        event = {"tool_name": "Edit", "tool_input": {"file_path": "/x"}, "cwd": WORKTREE, "permission_mode": "plan"}
        self.assertIsNone(decide(event))


if __name__ == "__main__":
    unittest.main()


# The coordinator runs in t1 on tab tbC of project p, here (machine "here"); t5 (tab tb5) and its
# helper t6 work on a task of p, laptop/t9 (laptop/tb9) on a task of project q. The laptop's own
# tb5 belongs to q.
TABS = {"t1": "here/tbC", "t5": "here/tb5", "t6": "here/tb5", "laptop/t9": "laptop/tb9"}
PROJECTS = {"here/tbC": "p", "here/tb5": "p", "laptop/tb9": "q", "desk/tb7": "p", "laptop/tb5": "q"}


class CoordinatorStops(Guarded):
    def setUp(self):
        super().setUp()
        lookups = []
        self.lookups = lookups

        def projects(own_tab, target_tab):
            lookups.append((own_tab, target_tab))
            return PROJECTS.get(own_tab), PROJECTS.get(target_tab) if target_tab != "here/tbC" else None

        for patcher in (mock.patch.dict(os.environ, {"HC_TERMINAL_ID": "t1"}),
                        mock.patch.object(guard_sessions, "this_machine", return_value="here"),
                        mock.patch.object(guard_sessions, "terminal_tab", side_effect=TABS.get),
                        mock.patch.object(guard_sessions, "board_projects", side_effect=projects)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_own_project_task_sessions(self):
        for command in ("hc kill t5", "hc interrupt t5", "hc kill t6", "herdr-app do tab.close tb5",
                        "herdr-app do tab.close --id desk/tb7", "herdr-app do tab.close '{\"id\": \"tb5\", \"confirmed\": true}'",
                        "herdr-app do terminal.kill --terminal t5"):
            self.assertAllowed(coordinator(command))

    def test_other_projects_and_its_own_session(self):
        for command in ("hc kill laptop/t9", "herdr-app do tab.close laptop/tb9", "herdr-app do tab.close laptop/tb5",
                        "hc kill t1", "hc interrupt t1",
                        "herdr-app do tab.close tbC", "herdr-app do space.close x", "herdr-app do tab.close"):
            self.assertDenied(coordinator(command), "never its own or another project's")

    def test_sessions_it_cannot_place(self):
        self.assertDenied(coordinator("hc kill t42"), "Couldn't tell")
        self.assertDenied(coordinator("herdr-app do tab.close tbX"), "Couldn't tell")
        with mock.patch.object(guard_sessions, "board_projects", side_effect=OSError("board down")):
            self.assertDenied(coordinator("hc kill t5"), "Couldn't tell")

    def test_workers_still_refused(self):
        self.assertDenied(worker("hc kill t5"), "Other sessions")
        self.assertEqual(self.lookups, [])


class TerminalTabs(unittest.TestCase):
    def test_a_helper_reads_its_parents_tab_on_the_parents_machine(self):
        infos = {"laptop/t6": {"labels": {}, "parent": "t5"}, "laptop/t5": {"labels": {"herdr.tab": "tb5"}},
                 "t6": {"labels": {}, "parent": "t5"}, "t5": {"labels": {"herdr.tab": "tb5"}}}
        with mock.patch.object(guard_sessions, "terminal_info", side_effect=infos.get), \
                mock.patch.object(guard_sessions, "this_machine", return_value="desk"):
            self.assertEqual(guard_sessions.terminal_tab("laptop/t6"), "laptop/tb5")
            self.assertEqual(guard_sessions.terminal_tab("t6"), "desk/tb5")
            self.assertIsNone(guard_sessions.terminal_tab("t42"))
