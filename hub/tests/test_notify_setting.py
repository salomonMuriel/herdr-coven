from typing import Any

from herdr_hub.board import BoardError
from herdr_hub.notify_setting import NotifySetting, wants_notice


class FakeBoard:
    def __init__(self, rows: list[dict[str, Any]] | None = None, error: Exception | None = None) -> None:
        self.rows = rows or []
        self.error = error
        self.queries = 0

    async def query(self, query: str, params: list[Any]) -> list[dict[str, Any]]:
        self.queries += 1
        if self.error:
            raise self.error
        return self.rows


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def setting(board: FakeBoard, clock: Clock | None = None) -> NotifySetting:
    return NotifySetting(board, clock or Clock())  # type: ignore[arg-type]


async def test_the_row_picks_coordinators() -> None:
    assert await setting(FakeBoard([{"mode": "coordinators"}])).mode() == "coordinators"


async def test_no_row_an_unknown_value_or_no_table_mean_everything() -> None:
    assert await setting(FakeBoard([])).mode() == "everything"
    assert await setting(FakeBoard([{"mode": "loud"}])).mode() == "everything"
    missing = FakeBoard(error=BoardError('the board refused: relation "settings" does not exist'))
    assert await setting(missing).mode() == "everything"


async def test_the_mode_is_cached_for_a_while() -> None:
    board, clock = FakeBoard([{"mode": "coordinators"}]), Clock()
    notify = setting(board, clock)
    await notify.mode()
    clock.now = 10
    await notify.mode()
    assert board.queries == 1
    clock.now = 20
    await notify.mode()
    assert board.queries == 2


def test_who_gets_noticed() -> None:
    assert wants_notice({"labels": {}})
    assert wants_notice({"labels": {"herdr.coordinator": "herdr"}})
    assert not wants_notice({"labels": {"herdr.run": "1"}})
    assert not wants_notice({"labels": {"herdr.coordinated": "herdr"}})


def test_a_sub_agent_follows_its_lead() -> None:
    worker = {"address": "t1", "labels": {"herdr.run": "1"}}
    coordinator = {"address": "t2", "labels": {"herdr.coordinator": "herdr"}}
    siblings = {"t1": worker, "t2": coordinator}
    assert not wants_notice({"address": "t3", "parent": "t1", "labels": {}}, siblings)
    assert wants_notice({"address": "t4", "parent": "t2", "labels": {}}, siblings)


async def test_a_blip_keeps_the_last_mode() -> None:
    board, clock = FakeBoard([{"mode": "coordinators"}]), Clock()
    notify = setting(board, clock)
    await notify.mode()
    board.error = BoardError("can't reach the board: timed out")
    clock.now = 20
    assert await notify.mode() == "coordinators"
