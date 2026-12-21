from herdr_hub.config import AlertsConfig
from herdr_hub.ntfy import Push
from herdr_hub.store import AgentStore
from herdr_hub.watch import WatchCheck

MINUTE = 60_000
TICK_MS = 10_000


class Harness:
    def __init__(self) -> None:
        self.now = 1_800_000_000_000
        self.store = AgentStore(["desk"])
        self.pushes: list[Push] = []
        self.ntfy_up = True
        self.watch = WatchCheck(self.store, AlertsConfig(), self.publish, lambda: self.now)

    async def publish(self, push: Push) -> bool:
        if not self.ntfy_up:
            return False
        self.pushes.append(push)
        return True

    def snapshot(self, *records: dict[str, object]) -> None:
        self.store.replace("desk", list(records))
        self.store.machines["desk"].since_ms = self.now

    def stamp(self, address: str = "t1", ago_ms: int = 0) -> None:
        labels = {"herdr.coordinator": "herdr-coven", "herdr.watch.at": str(self.now - ago_ms)}
        self.store.apply("desk", "labels", address, {"labels": labels})

    async def after(self, ms: int) -> None:
        """Ticks every 10 s, as the service does."""
        while ms > 0:
            step = min(TICK_MS, ms)
            self.now += step
            ms -= step
            await self.watch.tick()


def coordinator(address: str = "t1", stamp: int | None = None, **extra: object) -> dict[str, object]:
    labels = {"herdr.coordinator": "herdr-coven"}
    if stamp is not None:
        labels["herdr.watch.at"] = str(stamp)
    return {"address": address, "state": "live", "status": {"state": "idle"}, "labels": labels, **extra}


async def test_a_stale_stamp_pushes_once() -> None:
    harness = Harness()
    harness.snapshot(coordinator(stamp=harness.now))
    await harness.after(MINUTE)
    harness.stamp()
    await harness.after(2 * MINUTE)
    assert harness.pushes == []
    await harness.after(MINUTE)
    await harness.after(10 * MINUTE)
    [push] = harness.pushes
    assert push.title == "Herdr watch stopped on desk (herdr-coven coordinator)"
    assert push.message == "No watch pass for 2 min"
    assert push.click == "https://hub.example.ts.net:8096/agents/desk/t1"
    assert push.priority == 4


async def test_a_fresh_stamp_ends_the_incident_and_a_later_stop_pushes_again() -> None:
    harness = Harness()
    harness.snapshot(coordinator(stamp=harness.now))
    await harness.after(3 * MINUTE)
    assert len(harness.pushes) == 1
    harness.stamp()
    await harness.after(MINUTE)
    assert harness.watch.summary() == []
    await harness.after(2 * MINUTE)
    assert len(harness.pushes) == 2


async def test_a_missing_stamp_pushes_two_minutes_after_the_coordinator_appears() -> None:
    harness = Harness()
    harness.snapshot()
    await harness.after(10 * MINUTE)
    harness.store.apply("desk", "created", "t1", coordinator())
    await harness.after(MINUTE)
    await harness.after(MINUTE)
    assert harness.pushes == []
    await harness.after(MINUTE)
    [push] = harness.pushes
    assert push.message == "No watch pass since the coordinator started"


async def test_nothing_while_the_machine_stream_is_down() -> None:
    harness = Harness()
    harness.snapshot(coordinator(stamp=harness.now))
    harness.store.mark_disconnected("desk", "no events for 45 s")
    await harness.after(30 * MINUTE)
    assert harness.pushes == []


async def test_a_reconnect_gives_the_window_time_to_stamp() -> None:
    harness = Harness()
    harness.store.mark_disconnected("desk", "the stream closed")
    await harness.after(30 * MINUTE)
    harness.snapshot(coordinator(stamp=harness.now - 30 * MINUTE))
    await harness.after(MINUTE)
    harness.stamp()
    await harness.after(MINUTE)
    await harness.after(MINUTE)
    assert harness.pushes == []


async def test_an_incident_survives_a_stream_drop_without_a_second_push() -> None:
    harness = Harness()
    harness.snapshot(coordinator(stamp=harness.now))
    await harness.after(3 * MINUTE)
    harness.store.mark_disconnected("desk", "the stream closed")
    await harness.after(MINUTE)
    harness.snapshot(coordinator(stamp=harness.now - 4 * MINUTE))
    await harness.after(MINUTE)
    await harness.after(5 * MINUTE)
    assert len(harness.pushes) == 1


async def test_workers_and_finished_coordinators_are_ignored() -> None:
    harness = Harness()
    worker = {"address": "t2", "state": "live", "labels": {"herdr.coordinated": "herdr-coven"}}
    harness.snapshot(coordinator(stamp=harness.now, state="finished"), worker)
    await harness.after(30 * MINUTE)
    assert harness.pushes == []


async def test_a_failed_push_is_retried() -> None:
    harness = Harness()
    harness.ntfy_up = False
    harness.snapshot(coordinator(stamp=harness.now))
    await harness.after(3 * MINUTE)
    harness.ntfy_up = True
    await harness.after(10_000)
    await harness.after(10_000)
    assert len(harness.pushes) == 1


async def test_a_window_clock_ahead_of_the_pi_still_alerts_on_time() -> None:
    harness = Harness()
    harness.snapshot(coordinator(stamp=harness.now + 10 * MINUTE))
    await harness.after(2 * MINUTE)
    assert harness.pushes == []
    await harness.after(MINUTE)
    assert len(harness.pushes) == 1


async def test_a_restarted_coordinator_gets_a_fresh_grace() -> None:
    harness = Harness()
    harness.snapshot(coordinator(stamp=harness.now))
    for _ in range(6):
        await harness.after(10_000)
        harness.stamp()
    harness.store.apply("desk", "restarted", "t1", coordinator())
    await harness.after(2 * MINUTE)
    assert harness.pushes == []
    await harness.after(MINUTE)
    assert len(harness.pushes) == 1
