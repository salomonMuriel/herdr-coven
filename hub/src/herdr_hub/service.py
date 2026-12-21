import asyncio
from dataclasses import dataclass, field

from herdr_hub.alerts import Alerts
from herdr_hub.approvals import Approvals
from herdr_hub.backup_job import backup_job
from herdr_hub.board import Board
from herdr_hub.builtin_jobs import check_machines_job, load_state, save_state_job
from herdr_hub.cleanup_job import cleanup_job
from herdr_hub.config import Settings
from herdr_hub.digest_job import digest_job
from herdr_hub.follower import Follower
from herdr_hub.jobs import JobRunner
from herdr_hub.login_expiry import login_expiry_job
from herdr_hub.notify_setting import NotifySetting
from herdr_hub.ntfy import Ntfy
from herdr_hub.presence import PresenceCheck
from herdr_hub.remote import Remote
from herdr_hub.store import AgentStore
from herdr_hub.watch import WatchCheck


@dataclass
class Service:
    settings: Settings
    version: str
    store: AgentStore
    remote: Remote
    runner: JobRunner
    followers: list[Follower]
    alerts: Alerts
    approvals: Approvals
    board: Board
    watch: WatchCheck
    tasks: list[asyncio.Task[None]] = field(default_factory=list)

    def start(self) -> None:
        self.settings.data_dir.mkdir(parents=True, exist_ok=True)
        load_state(self.store, self.settings.data_dir)
        self.tasks = [asyncio.create_task(f.run(), name=f"events:{f.machine}") for f in self.followers]
        self.tasks += self.runner.start()
        self.tasks.append(asyncio.create_task(self.alerts.run(), name="alerts"))
        self.tasks.append(asyncio.create_task(self.watch.run(), name="watch"))

    async def stop(self) -> None:
        for task in self.tasks:
            task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)
        await self.runner.execute(self.runner.jobs["save-state"])


def build_service(settings: Settings, version: str) -> Service:
    store = AgentStore([machine.name for machine in settings.machines])
    remote = Remote(settings)
    followers = [Follower(machine.name, remote, store, settings.stall_seconds) for machine in settings.machines]
    board = Board(settings.board_config)
    ntfy = Ntfy(settings.alerts.ntfy_url, settings.alerts.topic)
    names = [machine.name for machine in settings.machines]
    presence = PresenceCheck(remote, names, settings.alerts.idle_seconds)
    alerts = Alerts(store, settings.alerts, presence.away, ntfy.send, notify_mode=NotifySetting(board).mode)
    runner = JobRunner([
        save_state_job(store, settings.data_dir),
        check_machines_job(store, remote),
        cleanup_job(settings, remote),
        digest_job(board, settings.digest, alerts.publish),
        backup_job(settings, remote, alerts.publish),
        login_expiry_job(settings, remote, alerts.publish),
    ])
    store.subscribe(alerts.on_change)
    approvals = Approvals()
    store.subscribe(approvals.on_change)
    watch = WatchCheck(store, settings.alerts, alerts.publish)
    return Service(settings, version, store, remote, runner, followers, alerts, approvals, board, watch)
