"""Docker rules for the run guard: an agent manages its own containers, never the board's
(named herdr-*) or another machine's. A container named after the agent's worktree is its own,
even when the worktree's name starts with herdr."""
import os
import re

from guard_paths import resolve
from guard_shell import option_values, remote_commands, subcommand

VALUE_OPTIONS = ("-H", "--host", "-c", "--context", "--config", "-l", "--log-level")
REMOTE_OPTIONS = ("-H", "--host", "-c", "--context")
CONTAINER_CHANGES = {"stop", "rm", "restart", "kill"}
COMPOSE_CHANGES = {"up", "down", "rm", "restart", "stop", "kill", "start", "create"}
COMPOSE_VALUE_OPTIONS = ("-f", "--file", "-p", "--project-name", "--project-directory", "--env-file", "--profile",
                         "--ansi", "--progress", "--parallel")
COMPOSE_DEFAULTS = ("compose.yaml", "compose.yml", "docker-compose.yml", "docker-compose.yaml")
# The board's own database and gateway run in containers named herdr-*.
BOARD = "herdr"
BOARD_CONTAINERS = {"herdr-db", "herdr-sql", "herdr-ntfy", "herdr-hub", "herdr-pi", "herdr-db-standby", "herdr-gateway"}
WORKTREE_FOLDERS = (os.sep + os.path.join(".claude", "worktrees") + os.sep, os.sep + os.path.join(".herdr", "worktrees") + os.sep)
BOARD_IN_COMPOSE = re.compile(r"^\s*(container_name:\s*['\"]?herdr|herdr[\w-]*:\s*$)", re.MULTILINE)

BOARD_OR_REMOTE = "Stopping the board's containers or containers on another machine waits for the person."
UNNAMED = "Name the containers literally; a list from docker ps or xargs can include the board's."


def option_value(words, options):
    return next(iter(option_values(words, options)), None)


def on_other_host(words, assignments):
    return option_value(words, REMOTE_OPTIONS) is not None or any(key == "DOCKER_HOST" for key, _ in assignments)


def container_change(words):
    """The containers a docker stop, rm, restart or kill names, or None when it isn't one."""
    if os.path.basename(words[0]) != "docker":
        return None
    sub, rest = subcommand(words, skip_with_value=VALUE_OPTIONS)
    if sub == "container" and rest:
        sub, rest = rest[0], rest[1:]
    return [w for w in rest if not w.startswith("-")] if sub in CONTAINER_CHANGES else None


def compose_words(words):
    """The arguments after `docker compose` or `docker-compose`, or None."""
    name = os.path.basename(words[0])
    if name == "docker-compose":
        return words[1:]
    if name != "docker":
        return None
    sub, rest = subcommand(words, skip_with_value=VALUE_OPTIONS)
    return rest if sub == "compose" else None


def compose_files(args, folder):
    files = [resolve(value, folder) for option, value in option_values(args, ("-f", "--file"))]
    directory = option_value(args, ("--project-directory",))
    base = resolve(directory[1], folder) if directory else folder
    return files or [os.path.join(base, name) for name in COMPOSE_DEFAULTS]


def names_board(path):
    try:
        with open(path) as handle:
            return bool(BOARD_IN_COMPOSE.search(handle.read()))
    except OSError:
        return False


def check_compose(words, folders, assignments, remote):
    args = compose_words(words)
    if args is None:
        return None
    sub, _ = subcommand(["compose", *args], skip_with_value=COMPOSE_VALUE_OPTIONS)
    if sub not in COMPOSE_CHANGES:
        return None
    project = option_value(args, ("-p", "--project-name"))
    project_env = next((value for key, value in assignments if key == "COMPOSE_PROJECT_NAME"), "")
    if words in remote or on_other_host(words, assignments) or (project and project[1].startswith(BOARD)) or project_env.startswith(BOARD):
        return BOARD_OR_REMOTE
    if any(names_board(path) for folder in folders for path in compose_files(args, folder)):
        return BOARD_OR_REMOTE
    return None


def worktree_name(cwd):
    """The task worktree's folder name the session runs in, or None outside one."""
    for marker in WORKTREE_FOLDERS:
        if marker in cwd + os.sep:
            parts = (cwd + os.sep).split(marker, 1)[1].split(os.sep)
            # ~/.herdr/worktrees/<repo>/<name>; .claude/worktrees/<name>
            name = parts[1] if marker.startswith(os.sep + ".herdr") else parts[0]
            return name or None
    return None


def boards(name, worktree):
    if name in BOARD_CONTAINERS:
        return True
    own = worktree and (name == worktree or name.startswith(worktree + "-"))
    return name.startswith(BOARD) and not own


def check_docker(command, runs, folders, assignments, cwd=""):
    remote = remote_commands(command)
    for words, places in zip(runs, folders):
        reason = check_compose(words, places, assignments, remote)
        if reason:
            return reason
        names = container_change(words)
        if names is None:
            continue
        worktree = worktree_name(cwd)
        if words in remote or on_other_host(words, assignments) or any(boards(n, worktree) for n in names):
            return BOARD_OR_REMOTE
        if not names or "$(" in command or "`" in command or any("$" in n for n in names):
            return UNNAMED
    return None
