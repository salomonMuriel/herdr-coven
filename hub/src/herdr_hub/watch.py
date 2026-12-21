"""Watch the window's watch: each pass labels the coordinator's terminal herdr.watch.at=<epoch ms>.

The window can't report its own stop, so the hub pushes when a live coordinator's stamp stops changing.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from herdr_hub.config import AlertsConfig
from herdr_hub.coordination import COORDINATOR, is_coordinator, labels_of
from herdr_hub.ntfy import Push
from herdr_hub.store import AgentStore, now_ms

log = logging.getLogger(__name__)

Record = dict[str, Any]
Key = tuple[str, str]

WATCH_AT = "herdr.watch.at"
TICK_SECONDS = 10.0


def stamp_of(record: Record) -> str | None:
    return labels_of(record).get(WATCH_AT) or None


# Timed by the hub's own clock from when the label last changed, so the window's clock doesn't matter.
@dataclass
class Seen:
    stamp: str | None
    changed_ms: int


@dataclass
class Coordinator:
    machine: str
    address: str
    record: Record
    connected_since_ms: int

    @property
    def key(self) -> Key:
        return (self.machine, self.address)


def stopped_push(coordinator: Coordinator, seen: Seen, now: int, agent_url: str) -> Push:
    project = labels_of(coordinator.record).get(COORDINATOR)
    title = f"Herdr watch stopped on {coordinator.machine} ({project} coordinator)"
    if seen.stamp is None:
        message = "No watch pass since the coordinator started"
    else:
        message = f"No watch pass for {max(1, round((now - seen.changed_ms) / 60_000))} min"
    click = agent_url.format(machine=coordinator.machine, address=coordinator.address)
    return Push(title, message, click, ["warning"], priority=4)


class WatchCheck:
    """One push per incident when a live coordinator's watch stamp hasn't changed for watch_stale_seconds."""

    def __init__(
        self,
        store: AgentStore,
        config: AlertsConfig,
        publish: Callable[[Push], Awaitable[bool]],
        clock: Callable[[], int] = now_ms,
    ):
        self.store = store
        self.config = config
        self.publish = publish
        self.clock = clock
        self.seen: dict[Key, Seen] = {}
        self.stopped: dict[Key, int] = {}

    async def run(self) -> None:
        while True:
            await asyncio.sleep(TICK_SECONDS)
            try:
                await self.tick()
            except Exception:
                log.exception("watch check failed")

    def coordinators(self) -> list[Coordinator]:
        """Live coordinators on machines whose stream is up; a machine down is its own alert."""
        return [
            Coordinator(machine, address, record, state.since_ms or 0)
            for machine, state in self.store.machines.items()
            if state.connected
            for address, record in state.terminals.items()
            if is_coordinator(record) and record.get("state") != "finished"
        ]

    def forget_gone(self, live: set[Key]) -> None:
        connected = {name for name, state in self.store.machines.items() if state.connected}
        for tracked in (self.seen, self.stopped):
            for key in [key for key in tracked if key[0] in connected and key not in live]:
                del tracked[key]

    def observe(self, coordinator: Coordinator, now: int) -> Seen:
        """The stamp as last seen; a new stamp value is a watch pass and ends an incident."""
        stamp = stamp_of(coordinator.record)
        seen = self.seen.get(coordinator.key)
        if seen is not None and seen.stamp == stamp:
            return seen
        if seen is not None and stamp is not None and self.stopped.pop(coordinator.key, None) is not None:
            log.info("%s/%s: watch is back", *coordinator.key)
        self.seen[coordinator.key] = Seen(stamp, now)
        return self.seen[coordinator.key]

    async def tick(self) -> None:
        now = self.clock()
        coordinators = self.coordinators()
        self.forget_gone({coordinator.key for coordinator in coordinators})
        stale_ms = self.config.watch_stale_seconds * 1000
        for coordinator in coordinators:
            seen = self.observe(coordinator, now)
            # A reconnect gives the window a fresh grace, but doesn't end an incident.
            quiet_since = max(seen.changed_ms, coordinator.connected_since_ms)
            if coordinator.key in self.stopped or now - quiet_since <= stale_ms:
                continue
            if await self.publish(stopped_push(coordinator, seen, now, self.config.agent_url)):
                self.stopped[coordinator.key] = now

    def summary(self) -> list[Record]:
        return [{"id": f"{machine}/{address}", "since_ms": at} for (machine, address), at in self.stopped.items()]
