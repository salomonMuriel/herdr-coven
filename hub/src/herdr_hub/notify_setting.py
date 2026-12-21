"""The board's "Notify me for" setting (schema/0022, key `notify`), and who it lets through.

Mirrors mods/projects/notify-rule.js: in "coordinators" mode only coordinators and sessions the
person started notify. The window labels a run's terminals herdr.run; a coordinator's workers
also carry herdr.coordinated. A missing table, row or unknown value means everything.
"""

import logging
import time
from collections.abc import Callable
from typing import Any, Literal

from herdr_hub.board import Board, BoardError
from herdr_hub.coordination import COORDINATED, is_coordinator, labels_of

log = logging.getLogger(__name__)

Record = dict[str, Any]
Mode = Literal["everything", "coordinators"]

EVERYTHING: Mode = "everything"
COORDINATORS: Mode = "coordinators"
RUN_LABEL = "herdr.run"
CACHE_SECONDS = 15.0
MISSING_TABLE = 'relation "settings" does not exist'
QUERY = "select value #>> '{}' as mode from settings where key = 'notify'"


def started_by_run(record: Record) -> bool:
    labels = labels_of(record)
    return bool(labels.get(RUN_LABEL) or labels.get(COORDINATED))


def lineage(record: Record, siblings: dict[str, Record]) -> list[Record]:
    """The record, then its parents on the same machine (a sub-agent's labels are on its lead)."""
    chain = [record]
    parent = record.get("parent")
    while parent and parent in siblings and siblings[parent] not in chain:
        chain.append(siblings[parent])
        parent = siblings[parent].get("parent")
    return chain


def wants_notice(record: Record, siblings: dict[str, Record] | None = None) -> bool:
    for each in lineage(record, siblings or {}):
        if is_coordinator(each):
            return True
        if started_by_run(each):
            return False
    return True


def mode_of(rows: list[Record]) -> Mode:
    value = rows[0].get("mode") if rows else None
    return COORDINATORS if value == COORDINATORS else EVERYTHING


class NotifySetting:
    def __init__(self, board: Board, clock: Callable[[], float] = time.monotonic):
        self.board = board
        self.clock = clock
        self.cached: tuple[float, Mode] | None = None

    # Only a missing table means everything; other errors keep the last mode for another while.

    async def mode(self) -> Mode:
        now = self.clock()
        if self.cached and now - self.cached[0] < CACHE_SECONDS:
            return self.cached[1]
        try:
            mode = mode_of(await self.board.query(QUERY, []))
        except (BoardError, OSError, ValueError) as error:
            log.warning("can't read the notify setting: %s", error)
            mode = EVERYTHING if MISSING_TABLE in str(error) or not self.cached else self.cached[1]
        self.cached = (now, mode)
        return mode
