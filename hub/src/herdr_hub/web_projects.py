"""The page's project routes: the overview, an agent's conversation, a project's specs, and
the person's answers to finished work and specs. Answers go to the project's coordinator when it
is live, through its window's watch with the other [board] messages (straight to its terminal
when no watch has stamped it lately); without one, the board or the task's agent takes them."""

import base64
import binascii
import time
from typing import Any

from fastapi import FastAPI, HTTPException, Response
from pydantic import BaseModel, Field

from herdr_hub.attention import agents_view
from herdr_hub.board import WEB_ACTOR, Board
from herdr_hub.hq_notes import DEFAULT_HQ, read_specs
from herdr_hub.overview_rows import project_rows
from herdr_hub.projects_view import assemble, board_snapshot, coordinator_terminal, tab_key
from herdr_hub.service import Service
from herdr_hub.store import now_ms
from herdr_hub.transcript import read_transcript
from herdr_hub.watch import stamp_of

Row = dict[str, Any]
# Mirrors WEB_ANSWER_PREFIX in mods/projects/coordinator-labels.js.
WEB_ANSWER_PREFIX = "herdr.board.web."
BOARD_PREFIX = "[board]"
# Mirrors MERGE_MESSAGE in bin/hb_workers.py, which bin/hb finishes on the agent's next hb done.
ICON_TYPES = {"png": "image/png", "jpg": "image/jpeg", "svg": "image/svg+xml", "webp": "image/webp", "gif": "image/gif"}
# An SVG opened on its own can't run scripts in the page's origin.
ICON_HEADERS = {"Cache-Control": "private, max-age=31536000, immutable", "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox"}
MERGE_MESSAGE = ("[coordinator] The person accepted this task. Rebase on the default branch if needed, merge your branch into it "
                 "and push, then run hb done with the merge commit. Don't deploy.")


class NoteBody(BaseModel):
    note: str = Field(min_length=1, max_length=20_000)


class SpecBody(BaseModel):
    file: str = Field(min_length=1, max_length=300, pattern=r"^specs/[^/]+\.md$")
    text: str = Field(default="", max_length=20_000)


def add_project_routes(app: FastAPI, service: Service, board: Board) -> None:
    store = service.store
    remote = service.remote
    stale_ms = service.settings.alerts.watch_stale_seconds * 1000

    async def send(record: Row, text: str) -> None:
        await remote.hc_json(record["machine"], "send", record["address"], text, timeout=60)

    async def task_of(task_id: str) -> Row:
        rows = await board.query(
            "select t.id, t.title, t.status, t.tab, t.machine, t.project_id, p.name as project"
            " from tasks t join projects p on p.id = t.project_id where t.id = $1",
            [task_id],
        )
        if not rows:
            raise HTTPException(404, "no such task")
        return rows[0]

    def task_agent(task: Row) -> Row | None:
        key = tab_key(task.get("tab"))
        for record in store.agents(task.get("machine")):
            if key and tab_key((record.get("labels") or {}).get("herdr.tab")) == key:
                return record
        return None

    @app.get("/api/overview")
    async def overview() -> dict[str, Any]:
        records = store.agents()
        agents = agents_view(records, approvals=service.approvals.pending_for())
        machines = {name: {"connected": state.connected, "error": state.error} for name, state in store.machines.items()}
        view = assemble(await board_snapshot(board), agents, records)
        return {**view, "rows": project_rows(view["projects"], now_ms()), "machines": machines}

    # The page asks with the icon's version in the query, so a new logo is a new address.
    @app.get("/api/projects/{project_id}/icon")
    async def project_icon(project_id: str) -> Response:
        rows = await board.query("select ext, data from project_icons where project_id = $1", [project_id])
        if not rows or rows[0].get("ext") not in ICON_TYPES:
            raise HTTPException(404, "no logo")
        try:
            content = base64.b64decode(rows[0]["data"], validate=True)
        except (binascii.Error, ValueError) as error:
            raise HTTPException(500, "the stored logo isn't valid base64") from error
        return Response(content, media_type=ICON_TYPES[rows[0]["ext"]], headers=ICON_HEADERS)

    @app.get("/api/transcript/{machine}/{address}")
    async def transcript(machine: str, address: str) -> dict[str, Any]:
        record = next((r for r in store.agents(machine) if r["address"] == address), None)
        if record is None:
            raise HTTPException(404, f"no agent {machine}/{address}")
        return {"items": await read_transcript(remote, record)}

    @app.get("/api/projects/{project_id}/specs")
    async def specs(project_id: str) -> dict[str, Any]:
        rows = await board.query(
            "select p.name, c.machine from projects p left join coordinators c on c.project_id = p.id where p.id = $1",
            [project_id],
        )
        if not rows:
            raise HTTPException(404, "no such project")
        machines = [m for m in [rows[0].get("machine"), *store.machines] if m]
        hq = board.setting("hq", DEFAULT_HQ)
        return {"specs": await read_specs(remote, list(dict.fromkeys(machines)), rows[0]["name"], hq)}

    async def tell_coordinator(project_id: str, text: str) -> bool:
        record = coordinator_terminal(store.agents(), project_id)
        if record is None:
            return False
        if not watched(record):
            await send(record, f"{BOARD_PREFIX} {text}")
            return True
        await remote.hc(record["machine"], "label", record["address"], f"{WEB_ANSWER_PREFIX}{time.time_ns()}={text}")
        return True

    def watched(record: Row) -> bool:
        stamp = stamp_of(record)
        return bool(stamp and stamp.isdigit() and now_ms() - int(stamp) < stale_ms)

    @app.post("/api/tasks/{task_id}/accept")
    async def accept(task_id: str) -> dict[str, Any]:
        task = await task_of(task_id)
        if task["status"] != "review":
            raise HTTPException(409, "the task isn't in Review")
        told = await tell_coordinator(task["project_id"], f"The person accepted {task['title']} ({task_id}) from the web page. Run hb accept {task_id}.")
        if told:
            return {"result": "Accepted; the coordinator has its agent merge it"}
        agent = task_agent(task)
        if agent is None:
            raise HTTPException(409, "the task's agent isn't running to merge it; approve it in Herdr")
        await board.query("update tasks set accepted_at = now(), updated_at = now() where id = $1", [task_id], actor=WEB_ACTOR)
        try:
            await send(agent, MERGE_MESSAGE)
        except Exception:
            await board.query("update tasks set accepted_at = null where id = $1", [task_id], actor=WEB_ACTOR)
            raise
        return {"result": "Accepted; its agent merges it, then it moves to Done"}

    @app.post("/api/tasks/{task_id}/send-back")
    async def send_back(task_id: str, body: NoteBody) -> dict[str, Any]:
        task = await task_of(task_id)
        note = body.note.strip()
        await board.query("update tasks set accepted_at = null where id = $1", [task_id], actor=WEB_ACTOR)
        if await tell_coordinator(task["project_id"], f"The person sent {task['title']} ({task_id}) back from the web page: {note}"):
            return {"result": "Sent to the coordinator"}
        agent = task_agent(task)
        if agent is None:
            raise HTTPException(409, "the task has no live agent or coordinator to take it")
        await send(agent, note)
        return {"result": "Sent to the task's agent"}

    @app.post("/api/projects/{project_id}/specs/approve")
    async def approve_spec(project_id: str, body: SpecBody) -> dict[str, Any]:
        extra = f" {body.text.strip()}" if body.text.strip() else ""
        if not await tell_coordinator(project_id, f"The person approved {body.file} from the web page.{extra}"):
            raise HTTPException(409, "the project's coordinator isn't running")
        return {"result": "Approved; the coordinator takes it from here"}

    @app.post("/api/projects/{project_id}/specs/comment")
    async def comment_spec(project_id: str, body: SpecBody) -> dict[str, Any]:
        if not body.text.strip():
            raise HTTPException(400, "write a comment")
        if not await tell_coordinator(project_id, f"On {body.file} the person says: {body.text.strip()}"):
            raise HTTPException(409, "the project's coordinator isn't running")
        return {"result": "Sent to the coordinator"}
