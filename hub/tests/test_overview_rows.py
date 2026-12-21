import base64
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from herdr_hub.board import Board
from herdr_hub.config import MachineConfig, Settings
from herdr_hub.overview_rows import agent_counts, project_rows
from herdr_hub.projects_view import assemble
from herdr_hub.service import build_service
from herdr_hub.web import create_web_app

ME = {"Tailscale-User-Login": "me@example.com"}
NOW = 1_000_000


def project(pid: str, *, agents: list[dict[str, Any]] | None = None, tasks: list[dict[str, Any]] | None = None,
            coordinator: dict[str, Any] | None = None, goals: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {"id": pid, "name": pid, "agents": agents or [], "tasks": tasks or [], "goals": goals or [], "coordinator": coordinator}


def test_agent_counts_leave_out_the_coordinator() -> None:
    coordinator = {"id": "m/c", "state": "working"}
    agents = [coordinator, {"id": "m/a", "state": "working"}, {"id": "m/b", "state": "blocked", "need": "blocked"},
              {"id": "m/d", "state": "idle", "need": "waiting"}, {"id": "m/e", "state": "done"}]
    assert agent_counts(agents, coordinator) == {"working": 1, "blocked": 1, "idle": 2, "total": 4}


def test_rows_put_a_coordinator_that_needs_you_first_then_the_most_recent() -> None:
    asking = {"id": "m/c", "state": "idle", "need": "waiting", "msg": "Which DB?", "status_ms": 1}
    projects = [
        project("old", tasks=[{"status": "todo", "updated_ms": 100}]),
        project("asks", agents=[asking], coordinator={"note": "Planning the release", "agent": asking}),
        project("new", tasks=[{"status": "review", "updated_ms": 900.0, "goal_id": "g"}, {"status": "doing", "updated_ms": None}],
                goals=[{"id": "g", "title": "Launch", "done": 3}]),
        project("stopped", coordinator={"note": "left over", "agent": None}),
    ]
    rows = project_rows(projects, NOW)
    assert [r["project_id"] for r in rows] == ["asks", "new", "old", "stopped"]
    first, recent, _, stopped = rows
    assert (first["state"], first["question"], first["note"]) == ("needs", "Which DB?", "Planning the release")
    assert first["agents"]["total"] == 0
    assert recent["tasks"] == {"review": 1, "doing": 1, "todo": 0}
    assert recent["goals"] == [{"id": "g", "title": "Launch", "open": 1, "done": 3}]
    assert (stopped["state"], stopped["note"]) == ("none", None)


def test_a_blocked_coordinator_names_its_prompt_and_a_working_one_is_activity_now() -> None:
    blocked = {"id": "m/c", "state": "blocked", "need": "blocked", "ask": "plan", "msg": "Ship it?"}
    [row] = project_rows([project("p", agents=[blocked], coordinator={"agent": blocked})], NOW)
    assert row["question"] == "Plan needs approval"
    unlabelled = {**blocked, "ask": None, "msg": "Reading specs"}
    [row] = project_rows([project("p", agents=[unlabelled], coordinator={"agent": unlabelled})], NOW)
    assert row["question"] == "Blocked on a prompt"
    working = {"id": "m/w", "state": "working", "status_ms": 5}
    [row] = project_rows([project("p", agents=[working])], NOW)
    assert row["activity_ms"] == NOW
    assert row["state"] == "none"


def test_goals_carry_their_done_count() -> None:
    snapshot = {
        "projects": [{"id": "p1", "name": "Atlas"}], "subprojects": [], "tasks": [], "coordinators": [],
        "goals": [{"id": "g1", "project_id": "p1", "title": "Deposits"}, {"id": "g2", "project_id": "p1", "title": "Ops"}],
        "goal_done": [{"goal_id": "g1", "done": 4}],
    }
    [atlas] = assemble(snapshot, [], [])["projects"]
    assert [g["done"] for g in atlas["goals"]] == [4, 0]


class IconBoard(Board):
    def __init__(self, settings: Settings, rows: list[dict[str, Any]]) -> None:
        super().__init__(settings.board_config)
        self.rows = rows

    async def query(self, query: str, params: list[Any], actor: Any = None) -> list[dict[str, Any]]:
        assert "project_icons" in query
        return self.rows


def icon_client(tmp_path: Path, rows: list[dict[str, Any]]) -> TestClient:
    settings = Settings(machines=[MachineConfig(name="desk", ssh="s@b")], data_dir=tmp_path, web_logins=["me@example.com"])
    return TestClient(create_web_app(build_service(settings, "test"), IconBoard(settings, rows)))


def test_the_logo_is_served_from_the_board(tmp_path: Path) -> None:
    svg = b"<svg xmlns='http://www.w3.org/2000/svg'/>"
    client = icon_client(tmp_path, [{"ext": "svg", "data": base64.b64encode(svg).decode()}])
    reply = client.get("/api/projects/p1/icon?v=abc", headers=ME)
    assert reply.status_code == 200
    assert reply.content == svg
    assert reply.headers["content-type"].startswith("image/svg+xml")
    assert "sandbox" in reply.headers["content-security-policy"]


def test_a_project_without_a_logo_is_not_found(tmp_path: Path) -> None:
    assert icon_client(tmp_path, []).get("/api/projects/p1/icon", headers=ME).status_code == 404
