"""The slot policy: each machine's count from the board config's hosts, the defaults from the deployed
mods/projects/chain.js, so the numbers live in one place."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

import herdr_config

DEFAULT_PATTERN = re.compile(r"export const DEFAULT_SLOTS = (\d+);")
PER_REPO_PATTERN = re.compile(r"export const PER_REPO = (\d+);")

# Same tasks as slotHolders in chain.js: In progress, and the last move out of To do was a run's claim.
HOLDS_SLOT = (
    "t.status = 'doing' and coalesce((select e.actor from task_events e where e.task_id = t.id and e.kind = 'moved'"
    " and e.before->>'status' = 'todo' and e.after->>'status' = 'doing' order by e.at desc limit 1) = 'run', false)"
)


@dataclass(frozen=True)
class SlotPolicy:
    machines: dict[str, int]
    per_repo: int


def chain_path() -> Path:
    app_home = os.environ.get("HERDR_APP_HOME") or str(Path.home() / ".config/herdr-app")
    return Path(app_home) / "mods/projects/chain.js"


def read_policy() -> SlotPolicy:
    path = chain_path()
    try:
        source = path.read_text()
    except OSError as error:
        raise ValueError(f"couldn't read {path}: {error.strerror}") from error
    default = DEFAULT_PATTERN.search(source)
    per_repo = PER_REPO_PATTERN.search(source)
    if not default or not per_repo:
        raise ValueError(f"no DEFAULT_SLOTS or PER_REPO in {path}")
    hosts = config_hosts()
    if not hosts:
        raise ValueError(f"no hosts in {herdr_config.CONFIG_PATH}")
    machines = {name: int(host.get("slots") or default.group(1)) for name, host in hosts.items()}
    return SlotPolicy(machines=machines, per_repo=int(per_repo.group(1)))


def config_hosts() -> dict[str, dict]:
    try:
        return herdr_config.hosts()
    except (OSError, ValueError, SystemExit) as error:
        raise ValueError(f"couldn't read {herdr_config.CONFIG_PATH}: {error}") from error
