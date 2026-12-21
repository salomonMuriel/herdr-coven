import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from herdr_hub.board import Board
from herdr_hub.config import MachineConfig, Settings
from herdr_hub.hq_notes import parse_specs, project_slug, read_specs
from herdr_hub.projects_view import assemble, repo_of
from herdr_hub.remote import HcResult
from herdr_hub.service import build_service
from herdr_hub.store import now_ms
from herdr_hub.transcript import parse_transcript, transcript_path
from herdr_hub.web import STATIC, create_web_app

ME = {"Tailscale-User-Login": "me@example.com"}


def line(entry: dict[str, Any]) -> str:
    return json.dumps(entry)


def test_transcript_keeps_the_conversation_and_drops_system_text() -> None:
    text = "\n".join([
        '{"type": "user", "message": {"content": "cut off by the ta',
        line({"type": "user", "message": {"content": "Add deposits to the store app"}}),
        line({"type": "user", "message": {"content": "<system-reminder>ignore</system-reminder>"}}),
        line({"type": "assistant", "message": {"content": [
            {"type": "text", "text": "Reading the schema first."},
            {"type": "tool_use", "name": "Bash", "input": {"command": "psql -c 'select 1'\nmore"}},
        ]}}),
        line({"type": "user", "message": {"content": [{"type": "tool_result", "content": "1"}]}}),
        line({"type": "assistant", "isSidechain": True, "message": {"content": [{"type": "text", "text": "subagent"}]}}),
    ])
    assert parse_transcript(text) == [
        {"role": "user", "text": "Add deposits to the store app"},
        {"role": "assistant", "text": "Reading the schema first."},
        {"role": "tool", "name": "Bash", "text": "psql -c 'select 1'"},
    ]


def test_transcript_path_matches_claude_codes_folder_names() -> None:
    assert transcript_path("/home/someone/git/acme/front_end", "abc") == "~/.claude/projects/-home-someone-git-acme-front-end/abc.jsonl"


def test_specs_read_title_and_status_and_put_drafts_first() -> None:
    output = "\x1especs/a.md\n# Deposits\nStatus: approved\n\nBody\x1especs/b.md\n# Walk-ins\n**Status:** draft\n"
    specs = parse_specs(output)
    assert [(s["file"], s["title"], s["status"]) for s in specs] == [("specs/b.md", "Walk-ins", "draft"), ("specs/a.md", "Deposits", "approved")]
    assert project_slug("Atlas Bridal") == "atlas-bridal"
    assert project_slug("example.com") == "example-com"
    assert project_slug("Søren Café") == "s-ren-cafe"


def test_agents_land_in_their_project() -> None:
    snapshot = {
        "projects": [{"id": "p1", "name": "Atlas"}, {"id": "p2", "name": "Acme"}],
        "subprojects": [{"id": "s1", "project_id": "p1", "name": "atlas-os", "repo": "atlas-os"},
                        {"id": "s2", "project_id": "p2", "name": "frontend", "repo": "acme/frontend"}],
        "goals": [{"id": "g1", "project_id": "p1", "title": "Deposits"}],
        "tasks": [{"id": "k1", "project_id": "p1", "title": "Add deposits", "status": "doing", "tab": "desk/tb1", "goal_id": "g1"}],
        "coordinators": [{"project_id": "p1", "machine": "desk", "tab": "desk/tb9", "note": "planning"}],
    }
    agents = [
        {"id": "desk/t1", "machine": "desk", "cwd": "/home/s/git/atlas-os/.claude/worktrees/x"},
        {"id": "desk/t9", "machine": "desk", "cwd": "/home/s/git/hq/atlas"},
        {"id": "desk/t3", "machine": "desk", "cwd": "/home/s/git/acme/frontend"},
        {"id": "desk/t4", "machine": "desk", "cwd": "/tmp"},
        {"id": "desk/t5", "machine": "desk", "cwd": "/home/s/git/scratch/x"},
    ]
    records = [
        {"id": "desk/t1", "labels": {"herdr.tab": "tb1"}},
        {"id": "desk/t9", "labels": {"herdr.coordinator": "p1"}},
        {"id": "desk/t3", "labels": {}},
        {"id": "desk/t4", "labels": {}},
        {"id": "desk/t5", "labels": {"herdr.project": "p2"}},
    ]
    view = assemble(snapshot, agents, records)
    atlas, acme = view["projects"]
    assert [a["id"] for a in atlas["agents"]] == ["desk/t1", "desk/t9"]
    assert atlas["agents"][0]["task_title"] == "Add deposits"
    assert atlas["coordinator"]["agent"]["id"] == "desk/t9"
    assert [a["id"] for a in acme["agents"]] == ["desk/t3", "desk/t5"]
    assert [a["repo_id"] for a in atlas["agents"]] == [None, None]
    assert [a["repo_id"] for a in acme["agents"]] == ["s2", None]
    assert [a["id"] for a in view["other"]] == ["desk/t4"]
    assert repo_of("/home/s/git/acme/frontend/src") == "acme/frontend"


class ShellRemote:
    def __init__(self, stdout: str) -> None:
        self.stdout = stdout
        self.commands: list[str] = []
        self.hc_calls: list[tuple[str, tuple[str, ...]]] = []

    async def hc(self, machine: str, *args: str, timeout: float = 30.0) -> str:
        self.hc_calls.append((machine, args))
        return ""

    async def hc_json(self, machine: str, *args: str, timeout: float = 30.0) -> Any:
        self.hc_calls.append((machine, args))
        return {}

    async def shell(self, machine: str, command: str, timeout: float = 30.0) -> HcResult:
        self.commands.append(command)
        return HcResult(0, self.stdout, "")


@pytest.fixture
def client_and_remote(tmp_path: Path) -> tuple[TestClient, ShellRemote]:
    settings = Settings(machines=[MachineConfig(name="desk", ssh="s@b")], data_dir=tmp_path, web_logins=["me@example.com"])
    service = build_service(settings, "test")
    remote = ShellRemote(line({"type": "user", "message": {"content": "hello"}}))
    service.remote = remote  # type: ignore[assignment]
    service.store.replace("desk", [
        {"address": "t1", "state": "live", "turn": 1, "status": {"state": "idle"}, "cwd": "/home/s/git/atlas-os",
         "labels": {"herdr.claude-session": "abc-123"}},
        {"address": "t2", "state": "live", "turn": 1, "status": {"state": "idle"}, "labels": {"herdr.claude-session": "x; rm -rf ~"}},
        {"address": "t3", "state": "live", "turn": 1, "status": {"state": "working"},
         "labels": {"herdr.coordinator": "p1", "herdr.watch.at": str(now_ms())}},
        {"address": "t4", "state": "live", "turn": 1, "status": {"state": "working"}, "labels": {"herdr.coordinator": "p2"}},
    ])
    return TestClient(create_web_app(service, Board(settings.board_config))), remote


def test_a_spec_comment_waits_for_the_coordinator_watch(client_and_remote: tuple[TestClient, ShellRemote]) -> None:
    client, remote = client_and_remote
    reply = client.post("/api/projects/p1/specs/comment", headers=ME, json={"file": "specs/a.md", "text": " Shorter, please. "})
    assert reply.status_code == 200
    [(machine, args)] = remote.hc_calls
    assert (machine, args[:2]) == ("desk", ("label", "t3"))
    key, line = args[2].split("=", 1)
    assert key.startswith("herdr.board.web.") and key.removeprefix("herdr.board.web.").isdigit()
    assert line == "On specs/a.md the person says: Shorter, please."


def test_a_coordinator_without_a_watch_gets_the_answer_straight(client_and_remote: tuple[TestClient, ShellRemote]) -> None:
    client, remote = client_and_remote
    assert client.post("/api/projects/p2/specs/comment", headers=ME, json={"file": "specs/a.md", "text": "Go"}).status_code == 200
    assert remote.hc_calls == [("desk", ("send", "t4", "[board] On specs/a.md the person says: Go"))]


def test_transcript_route_reads_the_session_file(client_and_remote: tuple[TestClient, ShellRemote]) -> None:
    client, remote = client_and_remote
    reply = client.get("/api/transcript/desk/t1", headers=ME)
    assert reply.json() == {"items": [{"role": "user", "text": "hello"}]}
    assert remote.commands == ["tail -c 3000000 ~/.claude/projects/-home-s-git-atlas-os/abc-123.jsonl"]


def test_transcript_route_refuses_odd_session_ids(client_and_remote: tuple[TestClient, ShellRemote]) -> None:
    client, remote = client_and_remote
    assert client.get("/api/transcript/desk/t2", headers=ME).json() == {"items": None}
    assert remote.commands == []
    assert client.get("/api/transcript/desk/t7", headers=ME).status_code == 404


def test_pages_and_scripts_are_served(client_and_remote: tuple[TestClient, ShellRemote]) -> None:
    client, _ = client_and_remote
    for path in ("/", "/projects", "/projects/p1", "/agents", "/agents/desk/t1"):
        assert client.get(path, headers=ME).status_code == 200
    files = [path.name for path in STATIC.iterdir() if path.suffix in (".js", ".css")]
    assert "page.js" in files
    for name in files:
        assert client.get(f"/static/{name}", headers=ME).status_code == 200, name
    assert client.post("/api/projects/p1/specs/approve", headers=ME, json={"file": "../etc/passwd"}).status_code == 422


async def test_specs_are_read_from_the_configured_hq_folder() -> None:
    commands: list[str] = []

    class SpecsRemote:
        async def shell(self, machine: str, command: str, timeout: float = 30.0) -> HcResult:
            commands.append(command)
            return HcResult(0, "\x1especs/a.md\n# Deposits\n", "")

    specs = await read_specs(SpecsRemote(), ["desk"], "Acme Site", "notes/hq")
    assert [s["title"] for s in specs] == ["Deposits"]
    assert commands[0].startswith('cd "$HOME"/notes/hq/acme-site/specs ')
