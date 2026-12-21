"""The person's own names, read from the board config, the board and this machine: what must
never appear in coven."""
from __future__ import annotations

import json
import re
import tomllib
import urllib.request
from pathlib import Path
from typing import Any

import herdr_config

TAILNET_HOST = re.compile(r"^[a-z0-9-]+\.([a-z0-9-]+)\.ts\.net$")


def host_names(address: str) -> set[str]:
    """`user@host:port` or a URL: the user, the host and, for a tailnet name, the tailnet."""
    bare = re.sub(r"^\w+://", "", address or "").split("/")[0]
    user, _, host = bare.rpartition("@")
    host = host.split(":")[0]
    names = {user, host, host.split(".")[0]}
    tailnet = TAILNET_HOST.match(host)
    if tailnet:
        names.add(tailnet.group(1))
    return {name for name in names if name and not re.fullmatch(r"[\d.]+", name)}


def config_terms(config: dict[str, Any]) -> set[str]:
    terms: set[str] = set()
    for hostname, machine in (config.get("machines") or {}).items():
        terms |= {hostname, hostname.split(".")[0], machine}
    for machine, host in (config.get("hosts") or {}).items():
        terms |= {machine, *host_names(host.get("ssh", ""))}
        if host.get("backup_dir"):
            terms.add(host["backup_dir"])
    for role in ("hub", "standby"):
        block = config.get(role) or {}
        terms |= {block.get("machine", ""), *host_names(block.get("ssh", "")), *host_names(block.get("host", ""))}
    terms |= host_names((config.get("board") or {}).get("host", ""))
    person = config.get("person") or ""
    terms |= {person, *person.split()}
    return {term for term in terms if term}


def board_names(config: dict[str, Any]) -> set[str]:
    board = config["board"]
    body = {"query": "select name, null as repo from projects union all select name, repo from subprojects", "params": []}
    request = urllib.request.Request(
        herdr_config.sql_endpoint(board["host"]), data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json", "Neon-Connection-String": board["url"]},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        rows = json.load(response)["rows"]
    names: set[str] = set()
    for row in rows:
        for value in (row.get("name"), row.get("repo")):
            if not value:
                continue
            names |= {value, *value.split("/"), *value.split()}
    return names


def hub_terms(path: Path) -> set[str]:
    """The hub's settings name the same machines, maybe by other ssh targets, and folders."""
    if not path.exists():
        return set()
    settings = tomllib.loads(path.read_text())
    terms = set(settings.get("web_logins") or [])
    for machine in settings.get("machines") or []:
        terms |= {machine.get("name", ""), *host_names(machine.get("ssh", "")), machine.get("backup_dir", "")}
    return {term for term in terms if term and term != "~/.local/share/herdr-board"}


def all_terms() -> set[str]:
    config = herdr_config.load()
    hub_settings = herdr_config.CONFIG_PATH.parent / "hub.toml"
    return config_terms(config) | hub_terms(hub_settings) | board_names(config) | {Path.home().name}
