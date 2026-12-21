import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from herdr_hub.config import MachineConfig, Settings
from herdr_hub.login_expiry import login_expiry, login_expiry_job
from herdr_hub.ntfy import Push
from herdr_hub.remote import HcError, HcResult

BOGOTA = timezone(timedelta(hours=-5))
NOW = datetime(2026, 12, 17, 9, 0, tzinfo=BOGOTA)


def status(expires_at: str | None) -> HcResult:
    record = {"loggedIn": True, "authMethod": "claude.ai"}
    if expires_at:
        record["loginExpiresAt"] = expires_at
    return HcResult(0, json.dumps(record), "")


class FakeRemote:
    """Stands in for ssh <machine> hc exec … claude auth status."""

    def __init__(self, results: dict[str, HcResult | HcError]):
        self.results = results
        self.calls: list[str] = []

    async def run(self, machine_name: str, args: list[str], timeout: float = 30.0) -> HcResult:
        self.calls.append(machine_name)
        result = self.results[machine_name]
        if isinstance(result, HcError):
            raise result
        return result


class Phone:
    def __init__(self, ok: bool = True):
        self.ok = ok
        self.pushes: list[Push] = []

    async def publish(self, push: Push) -> bool:
        self.pushes.append(push)
        return self.ok


class Clock:
    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now


def settings(data_dir: Path) -> Settings:
    machines = [MachineConfig(name="desk", ssh="b"), MachineConfig(name="laptop", ssh="m")]
    return Settings(machines=machines, data_dir=data_dir)


def job_for(tmp_path: Path, remote: FakeRemote, phone: Phone, clock: Clock | None = None):
    return login_expiry_job(settings(tmp_path), remote, phone.publish, clock or Clock())


def test_reads_the_limit_and_ignores_output_without_one() -> None:
    assert login_expiry(status("2026-12-03T20:54:08.710Z").stdout) == datetime(
        2026, 12, 3, 20, 54, 8, 710000, tzinfo=timezone.utc
    )
    assert login_expiry(json.dumps({"loggedIn": False})) is None
    assert login_expiry("zsh: command not found: claude") is None


async def test_the_laptop_past_its_limit_alerts_with_machine_date_and_command(tmp_path: Path) -> None:
    remote = FakeRemote({"desk": status("2027-01-14T20:21:14.483Z"), "laptop": status("2026-12-03T20:54:08.710Z")})
    phone = Phone()
    result = await job_for(tmp_path, remote, phone).run()
    assert [push.title for push in phone.pushes] == ["Claude login on laptop ended 2026-12-03"]
    assert phone.pushes[0].message == "Run claude auth login on laptop."
    assert result == "desk: until 2027-01-14, laptop: alerted, 2026-12-03"


async def test_within_three_days_alerts_and_more_does_not(tmp_path: Path) -> None:
    soon = (NOW + timedelta(days=2, hours=23)).isoformat()
    later = (NOW + timedelta(days=3, hours=1)).isoformat()
    remote = FakeRemote({"desk": status(soon), "laptop": status(later)})
    phone = Phone()
    await job_for(tmp_path, remote, phone).run()
    assert [push.title for push in phone.pushes] == ["Claude login on desk ends 2026-12-20"]


async def test_no_alert_when_both_have_more_than_three_days(tmp_path: Path) -> None:
    remote = FakeRemote({"desk": status("2027-01-14T20:21:14Z"), "laptop": status("2027-01-12T20:54:08Z")})
    phone = Phone()
    await job_for(tmp_path, remote, phone).run()
    assert phone.pushes == []


async def test_once_a_day_per_machine_across_checks_and_restarts(tmp_path: Path) -> None:
    remote = FakeRemote({"desk": status("2027-01-14T20:21:14Z"), "laptop": status("2026-12-03T20:54:08Z")})
    phone = Phone()
    clock = Clock()
    job = job_for(tmp_path, remote, phone, clock)
    await job.run()
    clock.now = NOW + timedelta(hours=1)
    assert await job.run() == "desk: checked today, laptop: checked today"
    restarted = job_for(tmp_path, remote, phone, clock)
    assert await restarted.run() == "desk: until 2027-01-14, laptop: alerted today"
    assert len(phone.pushes) == 1
    clock.now = NOW + timedelta(days=1)
    await job.run()
    assert len(phone.pushes) == 2


async def test_an_unreachable_machine_is_skipped_quietly_and_tried_again(tmp_path: Path) -> None:
    remote = FakeRemote({
        "desk": status("2027-01-14T20:21:14Z"),
        "laptop": HcResult(255, "", "ssh: connect to host laptop: Operation timed out"),
    })
    phone = Phone()
    clock = Clock()
    job = job_for(tmp_path, remote, phone, clock)
    assert await job.run() == "desk: until 2027-01-14, laptop: no answer"
    remote.results["laptop"] = HcError("laptop", "timeout", "took over 30 s")
    clock.now = NOW + timedelta(hours=1)
    assert await job.run() == "desk: checked today, laptop: no answer"
    assert phone.pushes == []
    remote.results["laptop"] = status("2026-12-03T20:54:08Z")
    clock.now = NOW + timedelta(hours=2)
    await job.run()
    assert [push.title for push in phone.pushes] == ["Claude login on laptop ended 2026-12-03"]


async def test_a_failed_push_is_tried_again_next_check(tmp_path: Path) -> None:
    remote = FakeRemote({"desk": status("2027-01-14T20:21:14Z"), "laptop": status("2026-12-03T20:54:08Z")})
    phone = Phone(ok=False)
    clock = Clock()
    job = job_for(tmp_path, remote, phone, clock)
    assert (await job.run()).endswith("laptop: push failed")
    phone.ok = True
    clock.now = NOW + timedelta(hours=1)
    assert (await job.run()).endswith("laptop: alerted, 2026-12-03")
    assert len(phone.pushes) == 2
