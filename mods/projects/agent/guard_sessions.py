"""Stopping sessions: `hc kill|interrupt` and `herdr-app do tab.close|space.close|terminal.kill`.

A worker never stops another session. A coordinator may stop the sessions of its own project's
tasks: the target's tab must be a task's (or task part's) tab in the project whose coordinator
runs in this terminal's tab. Its own session, other projects' and anything it can't place stay
refused.
"""
import json
import os
import socket
import subprocess
import urllib.request

import coordinator_guard

OTHERS = "Other sessions belong to other tasks; don't stop them."
NOT_OURS = "A coordinator stops only its own project's task sessions, never its own or another project's."
UNKNOWN = "Couldn't tell which task's session {target} is, so it stays; name the terminal or tab it runs in."
HC_STOPS = {"kill", "interrupt"}
APP_STOPS = {"tab.close", "space.close", "terminal.kill"}
LOOKUP_TIMEOUT = 5

# Tabs are stored as "machine/tab"; one stored without a machine matches the bare id.
PROJECTS_SQL = (
    "select (select project_id from coordinators where tab in ($1, $2) limit 1) as own,"
    " coalesce((select project_id from tasks where tab in ($3, $4) limit 1),"
    " (select t.project_id from task_repos r join tasks t on t.id = r.task_id where r.tab in ($3, $4) limit 1)) as target"
)


def positional(words):
    return [w for w in words if not w.startswith("-")]


def option(words, name):
    for index, word in enumerate(words):
        if word == name and index + 1 < len(words):
            return words[index + 1]
        if word.startswith(name + "="):
            return word.split("=", 1)[1]
    return None


def app_argument(rest, key):
    """`--key value`, or the key of a JSON object argument."""
    value = option(rest, f"--{key}")
    if value:
        return value
    for word in rest:
        try:
            parsed = json.loads(word)
        except ValueError:
            continue
        if isinstance(parsed, dict) and isinstance(parsed.get(key), str):
            return parsed[key]
    return None


def stop_of(name, sub, rest):
    """What a stop command targets: ("terminal", t), ("tab", id), ("space", None) or ("tab", None)
    for a tab close without an id. None when the command stops nothing."""
    if name == "hc" and sub in HC_STOPS:
        args = positional(rest)
        return ("terminal", args[0] if args else None)
    if name != "herdr-app" or sub != "do" or not rest or rest[0] not in APP_STOPS:
        return None
    command, args = rest[0], rest[1:]
    if command == "space.close":
        return ("space", None)
    if command == "terminal.kill":
        return ("terminal", app_argument(args, "terminal") or next(iter(positional(args)), None))
    return ("tab", app_argument(args, "id") or next(iter(positional(args)), None))


def bare(identifier):
    return identifier.rsplit("/", 1)[-1]


def terminal_info(address):
    result = subprocess.run(["hc", "get", address, "--json"], capture_output=True, text=True, timeout=LOOKUP_TIMEOUT)
    if result.returncode != 0:
        return None
    return json.loads(result.stdout)


def sql_endpoint(host):
    """board.host is a bare host (https) or a base URL, as bin/herdr_config.py reads it."""
    base = host.rstrip("/") if "://" in host else f"https://{host}"
    return f"{base}/sql"


def board_config():
    with open(coordinator_guard.BOARD_CONFIG) as handle:
        return json.load(handle)


def this_machine():
    """This machine's name on the board, as the window names it."""
    host = socket.gethostname()
    names = board_config().get("machines") or {}
    if host in names:
        return names[host]
    short = host.split(".")[0].lower()
    return next((name for key, name in names.items() if key.split(".")[0].lower() == short), host.split(".")[0])


def qualified(identifier, machine):
    return identifier if "/" in identifier else f"{machine}/{identifier}"


def terminal_tab(address):
    """The Herdr tab a terminal sits in, as "machine/tab", walking up to the parent of an hc run
    helper."""
    remote = "/" in address
    machine = address.rsplit("/", 1)[0] if remote else this_machine()
    seen = set()
    while address and address not in seen:
        seen.add(address)
        info = terminal_info(address)
        if not info:
            return None
        tab = (info.get("labels") or {}).get("herdr.tab")
        if tab:
            return qualified(tab, machine)
        parent = info.get("parent")
        # A remote terminal's parent comes back bare, as its own machine names it.
        address = qualified(parent, machine) if parent and remote else parent
    return None


def board_projects(own_tab, target_tab):
    """(project of the coordinator in own_tab, project of the task in target_tab); both "machine/tab"."""
    board = board_config()["board"]
    params = [own_tab, bare(own_tab), target_tab, bare(target_tab)]
    request = urllib.request.Request(
        sql_endpoint(board["host"]),
        data=json.dumps({"query": PROJECTS_SQL, "params": params}).encode(),
        headers={"Content-Type": "application/json", "Neon-Connection-String": board["url"]},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=LOOKUP_TIMEOUT) as response:
        rows = json.loads(response.read()).get("rows") or [{}]
    return rows[0].get("own"), rows[0].get("target")


def coordinator_reason(kind, target):
    own_terminal = os.environ.get("HC_TERMINAL_ID")
    if kind == "space" or not target or not own_terminal:
        return NOT_OURS
    if kind == "terminal" and target == own_terminal:
        return NOT_OURS
    try:
        own_tab = terminal_tab(own_terminal)
        target_tab = terminal_tab(target) if kind == "terminal" else qualified(target, this_machine())
        if not own_tab or not target_tab:
            return UNKNOWN.format(target=target)
        if own_tab == target_tab:
            return NOT_OURS
        own, other = board_projects(own_tab, target_tab)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        return UNKNOWN.format(target=target)
    if not own or not other:
        return UNKNOWN.format(target=target) if own else NOT_OURS
    return None if own == other else NOT_OURS


def check_stop(name, sub, rest, coordinator):
    stop = stop_of(name, sub, rest)
    if not stop:
        return None
    return coordinator_reason(*stop) if coordinator else OTHERS
