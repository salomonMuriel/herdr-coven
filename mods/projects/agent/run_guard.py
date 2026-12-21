#!/usr/bin/env python3
"""PreToolUse hook for agents a Herdr run starts unattended.

It answers every permission question itself: calls are allowed so the agent never waits on
a prompt, and only what is irreversible or reaches production or shared state is refused,
with a reason, so the agent takes another route. Questions to the person are refused too: the
agent decides and notes it. In plan mode the plan's approval and the edits are left to Claude
Code. On any error it stays silent, so Claude Code's normal checks apply.

Rules look only at what a command runs (guard_shell.commands), so mentioning a deploy in
a note, a commit message or a file the agent edits is never refused.

With --coordinator it guards a project's coordinator: the same refusals, except that it may run
the repo's deploy scripts and stop its own project's task sessions (guard_sessions), plus board
SQL (coordinator_guard).
"""
import json
import os
import re
import sys

from coordinator_guard import ASK, check_coordinator_bash
from guard_docker import check_docker
from guard_folders import command_targets, possible_folders
from guard_neon import check_drizzle, check_neon, is_neon
from guard_paths import HOME, inside, resolve
from guard_sessions import check_stop
from guard_shell import assignments, commands, option_values, remote_commands, subcommand, written_files

PROTECTED = [os.path.join(HOME, p) for p in (".config/herdr-app", ".config/herdr-board", ".config/gh", ".claude", ".ssh")]
WORKTREES = os.sep + os.path.join(".claude", "worktrees") + os.sep

DECIDE = ("This is an unattended run and nobody can answer. Make the reasonable call yourself, "
          "record it with hb note, and list your assumptions in the hb done summary. Use hb ask "
          "only if you truly can't continue (a missing credential or access), then keep going on "
          "whatever else you can.")
DEPLOY = ("Running a deploy waits for the person's review; editing or testing deploy code is fine. "
          "Merge to main and finish with hb done.")
PRODUCTION_DEPLOY = "Production deploys wait for the person's review."
NOTHING_RAN = "None of this command ran; run the allowed parts on their own."
# A run started in plan mode leaves these to Claude Code: the person approves the plan, and
# until then its plan-mode rules allow writing only the plan file.
PLAN_MODE_OWN = {"ExitPlanMode", "Edit", "Write", "MultiEdit", "NotebookEdit"}
EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")

DEPLOY_SCRIPTS = {"deploy", "deploy-hub", "deploy-standby", "deploy-gateway", "move-checkout", "migrate", "board-failover"}
# migrate applies schema files to the live board; a coordinator runs it with a deploy it was told to make.
COORDINATOR_DEPLOYS = {"deploy", "deploy-hub", "migrate"}
MAIN_CHECKOUT_GIT = {"checkout", "switch", "reset", "clean", "stash", "rebase"}
DESTRUCTIVE_SQL = re.compile(r"\b(drop\s+(table|database|schema)|truncate\s+table)\b", re.IGNORECASE)
SQL_TOOLS = {"psql", "neonctl", "sqlite3"}
GLOB = re.compile(r"[*?\[]")


def main_checkout(cwd):
    return cwd.split(WORKTREES)[0] if WORKTREES in cwd + os.sep else None


def in_worktree(path):
    return WORKTREES in path + os.sep or os.sep + os.path.join(".herdr", "worktrees") + os.sep in path + os.sep


def shared_config(path):
    return any(inside(path, root) for root in PROTECTED)


def targets_production(words):
    flags = words[1:]
    named = any(w in ("--prod", "--production") or w.startswith(("--prod=", "--target=prod")) for w in flags)
    return named or any(w == "--target" and nxt.startswith("prod") for w, nxt in zip(flags, flags[1:]))


def deploy_reason(words, coordinator):
    name = os.path.basename(words[0])
    sub, rest = subcommand(words)
    if name in DEPLOY_SCRIPTS:
        return None if coordinator and name in COORDINATOR_DEPLOYS else DEPLOY
    if name == "vercel" and (sub in ("promote", "rollback") or targets_production(words)):
        return PRODUCTION_DEPLOY
    if name == "netlify" and sub == "deploy" and any(w == "-p" or w.startswith("--prod") for w in rest):
        return PRODUCTION_DEPLOY
    if (name in ("fly", "flyctl") and sub == "deploy") or (name == "railway" and sub == "up"):
        return PRODUCTION_DEPLOY
    return None


def git_targets(words, places, call):
    """The folders a git call changes: where it runs, -C, and --git-dir/--work-tree or GIT_DIR/GIT_WORK_TREE."""
    named = [value for _, value in option_values(words, ("--git-dir", "--work-tree"))]
    named += [value for key, value in call["assignments"] if key in ("GIT_DIR", "GIT_WORK_TREE")]
    targets = command_targets(words, places)
    return targets + [resolve(value, place) for value in named for place in places]


def check_git(words, places, call):
    sub, rest = subcommand(words)
    if sub == "push" and any(w in ("-f", "--force") or w.startswith("--force") or w.startswith("+") for w in rest):
        return "Force-pushing can destroy other work. Rebase and push normally."
    cwd = call["cwd"]
    targets = git_targets(words, places, call)
    checkout = main_checkout(cwd)
    if checkout and sub in MAIN_CHECKOUT_GIT and any(inside(t, checkout) and not inside(t, cwd) for t in targets):
        return "The main checkout belongs to the person; work only in your worktree."
    hard = (sub == "reset" and "--hard" in rest) or (sub == "clean" and any(w.startswith("-") and "f" in w for w in rest))
    if hard and any(not in_worktree(t) for t in targets):
        return "Hard resets and cleans only inside a task worktree; a checkout's uncommitted work would be lost."
    return None


def deleted_folder(target):
    """The folder a recursive delete may reach: the target, or a glob's folder. None when it can't be told."""
    expanded = os.path.expandvars(target)
    if "$" in expanded:
        return None
    if GLOB.search(expanded):
        return os.path.dirname(expanded.split("*")[0].split("?")[0].split("[")[0]) or "."
    return expanded


def check_rm(words, places, cwd):
    if os.path.basename(words[0]) != "rm" or not any(a.startswith("-") and "r" in a.lower() for a in words[1:]):
        return None
    keep = [HOME, *PROTECTED, main_checkout(cwd)]
    for target in (a for a in words[1:] if not a.startswith("-")):
        folder = deleted_folder(target)
        if folder is None:
            return f"Name the folder to delete recursively literally ({target}); it could reach your home or the main checkout."
        for full in (resolve(folder, place) for place in places):
            if shared_config(full) or any(k and inside(k, full) for k in keep):
                return f"Recursive delete of {target} would take shared config, your home or the main checkout with it."
    return None


def check_command(words, places, call):
    name = os.path.basename(words[0])
    sub, rest = subcommand(words)
    reason = deploy_reason(words, call["coordinator"])
    if reason:
        return reason
    if name == "git":
        return check_git(words, places, call)
    if is_neon(words):
        reason = check_neon(words, places[0])
        if reason:
            return reason
    reason = check_drizzle(words, call, command_targets(words, places))
    if reason:
        return reason
    if name in SQL_TOOLS and DESTRUCTIVE_SQL.search(" ".join(words[1:])):
        return "Destructive SQL waits for the person."
    return check_stop(name, sub, rest, call["coordinator"]) or check_rm(words, places, call["cwd"])


def check_writes(command, runs, folders):
    every_folder = list(dict.fromkeys(f for places in folders for f in places))
    for target in written_files(command, runs):
        if any(shared_config(resolve(target, folder)) for folder in every_folder):
            return f"{target} is shared by every session; don't change it from a task."
    return None


def check_bash(command, cwd, coordinator=False):
    runs = commands(command)
    folders = possible_folders(command, runs, cwd)
    call = {"cwd": cwd, "coordinator": coordinator, "assignments": assignments(command), "runs": runs,
            "remote": remote_commands(command)}
    for words, places in zip(runs, folders):
        reason = check_command(words, places, call)
        if reason:
            return reason
    return check_docker(command, runs, folders, call["assignments"], cwd) or check_writes(command, runs, folders)


def check_write(path, cwd):
    if path and shared_config(resolve(path, cwd)):
        return f"{path} is shared by every session; don't change it from a task."
    return None


def bash_reason(command, cwd, coordinator):
    reason = check_bash(command, cwd, coordinator) or (check_coordinator_bash(command) if coordinator else None)
    if reason and len(commands(command)) > 1:
        return f"{reason} {NOTHING_RAN}"
    return reason


def decide(event, coordinator=False):
    tool = event.get("tool_name", "")
    data = event.get("tool_input", {}) or {}
    cwd = event.get("cwd") or os.getcwd()
    if not coordinator and event.get("permission_mode") == "plan" and tool in PLAN_MODE_OWN:
        return None
    if tool == "AskUserQuestion":
        return "deny", ASK if coordinator else DECIDE
    if tool == "Bash":
        reason = bash_reason(data.get("command", ""), cwd, coordinator)
    elif tool in EDIT_TOOLS:
        reason = check_write(data.get("file_path") or data.get("notebook_path"), cwd)
    else:
        reason = None
    allowed = "Coordinator: allowed by the run guard." if coordinator else "Unattended run: allowed by the run guard."
    return ("deny", reason) if reason else ("allow", allowed)


def main():
    try:
        outcome = decide(json.load(sys.stdin), "--coordinator" in sys.argv[1:])
    except Exception:
        return
    if outcome is None:
        return
    decision, reason = outcome
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": decision, "permissionDecisionReason": reason}}))


if __name__ == "__main__":
    main()
