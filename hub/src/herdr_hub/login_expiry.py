"""Pushes when a machine's claude.ai login ends within WARN_DAYS or has ended.

`claude auth status` keeps `loggedIn` true past the limit, so only `loginExpiresAt` tells.
Each window toasts the same alert (mods/projects/login-alerts.js).
"""

import json
import logging
from collections.abc import Awaitable, Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Protocol

from herdr_hub.config import Settings
from herdr_hub.jobs import Job
from herdr_hub.ntfy import Push
from herdr_hub.remote import HcError, HcResult

log = logging.getLogger(__name__)

WARN_DAYS = 3
# Through hc exec, so it runs in the hc server's session: on macOS a plain ssh shell can't
# read the login from the Keychain and reports loggedIn false.
STATUS = ["exec", "sh", "-c", 'PATH="$HOME/.local/bin:$PATH" claude auth status --json']
CHECK_EVERY = 3600


class NoAnswer(Exception):
    pass


class HcRunner(Protocol):
    async def run(self, machine_name: str, args: list[str], timeout: float = 30.0) -> HcResult: ...


def login_expiry(stdout: str) -> datetime | None:
    """The limit, or None when the output has none (logged out, another auth method)."""
    try:
        value = json.loads(stdout).get("loginExpiresAt")
        expires_at = datetime.fromisoformat(value) if isinstance(value, str) else None
    except (ValueError, AttributeError):
        return None
    if expires_at is not None and expires_at.tzinfo is None:
        return expires_at.replace(tzinfo=UTC)
    return expires_at


def is_expiring(expires_at: datetime, now: datetime) -> bool:
    return expires_at - now <= timedelta(days=WARN_DAYS)


def login_push(machine: str, expires_at: datetime, now: datetime, click: str) -> Push:
    ended = expires_at <= now
    day = expires_at.astimezone(now.tzinfo).date().isoformat()
    title = f"Claude login on {machine} {'ended' if ended else 'ends'} {day}"
    return Push(title, f"Run claude auth login on {machine}.", click, ["key"], priority=4)


class AlertedDays:
    """The day each machine was last alerted, kept in data_dir so a restart doesn't alert again."""

    def __init__(self, path: Path):
        self.path = path

    def read(self) -> dict[str, str]:
        try:
            return json.loads(self.path.read_text())
        except (OSError, ValueError):
            return {}

    def alerted_on(self, machine: str, day: date) -> bool:
        return self.read().get(machine) == day.isoformat()

    def remember(self, machine: str, day: date) -> None:
        self.path.write_text(json.dumps({**self.read(), machine: day.isoformat()}))


async def read_expiry(remote: HcRunner, machine: str) -> datetime | None:
    """The limit, or None when the machine answered without one."""
    try:
        result = await remote.run(machine, STATUS)
    except HcError as error:
        raise NoAnswer(error.kind) from error
    expires_at = login_expiry(result.stdout)
    if expires_at is None and result.code != 0:
        raise NoAnswer(result.stderr.strip() or f"exit {result.code}")
    return expires_at


def login_expiry_job(
    settings: Settings,
    remote: HcRunner,
    publish: Callable[[Push], Awaitable[bool]],
    clock: Callable[[], datetime] = lambda: datetime.now().astimezone(),
) -> Job:
    """Hourly, it reads each machine that hasn't answered yet today: once a day per machine,
    and a machine that was off is tried again the next hour. Unreachable ones stay quiet."""
    alerted = AlertedDays(settings.data_dir / "login-alerts.json")
    checked_on: dict[str, date] = {}

    async def check(machine: str, now: datetime) -> str:
        if checked_on.get(machine) == now.date():
            return f"{machine}: checked today"
        try:
            expires_at = await read_expiry(remote, machine)
        except NoAnswer as error:
            log.info("%s: no login status: %s", machine, error)
            return f"{machine}: no answer"
        result = await alert(machine, expires_at, now)
        if result != "push failed":
            checked_on[machine] = now.date()
        return f"{machine}: {result}"

    async def alert(machine: str, expires_at: datetime | None, now: datetime) -> str:
        if expires_at is None:
            return "no login limit"
        if not is_expiring(expires_at, now):
            return f"until {expires_at.date().isoformat()}"
        if alerted.alerted_on(machine, now.date()):
            return "alerted today"
        if not await publish(login_push(machine, expires_at, now, settings.digest.url)):
            return "push failed"
        alerted.remember(machine, now.date())
        return f"alerted, {expires_at.date().isoformat()}"

    async def login_expiry_check() -> str:
        now = clock()
        return ", ".join([await check(machine.name, now) for machine in settings.machines])

    return Job("login-expiry", login_expiry_check, every=CHECK_EVERY, run_at_start=True)
