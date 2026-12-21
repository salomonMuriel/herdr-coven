"""The page's projects: each with its coordinator, goals, open tasks and live agents, each
agent under the repo it works in, as the Herdr sidebar shows them.

Agents are matched to a task by their herdr.tab label, to a coordinator by herdr.coordinator,
to a project they were dragged into by herdr.project, and otherwise to a repo by the folder
they work in (~/git/<repo>).
"""

from typing import Any

from herdr_hub.board import Board
from herdr_hub.coordination import COORDINATOR, labels_of

Row = dict[str, Any]

TASK_FIELDS = ("id, project_id, goal_id, kind, title, status, report, report_kind, tab, machine, subproject_id,"
               " extract(epoch from greatest(updated_at, reported_at)) * 1000 as updated_ms")
# Done tasks count over the window the Herdr board loads, so both show the same goal counts.
GOAL_DONE = ("select goal_id, count(*)::int as done from tasks where {live} and status = 'done' and goal_id is not null"
             " and done_at > now() - interval '30 days' group by goal_id")


async def board_snapshot(board: Board) -> dict[str, list[Row]]:
    live = "project_id in (select id from projects where not archived)"
    queries = [
        ("select id, name, kind, color, icon from projects where not archived order by position, name", []),
        (f"select id, project_id, name, repo from subprojects where {live} order by position, name", []),
        (f"select id, project_id, title, notes, status from goals where {live} and status = 'active' order by position, created_at", []),
        (f"select {TASK_FIELDS} from tasks where {live} and status <> 'done' order by position", []),
        (f"select project_id, machine, tab, note from coordinators where {live}", []),
        (GOAL_DONE.format(live=live), []),
    ]
    projects, subprojects, goals, tasks, coordinators, goal_done = await board.transaction(queries, ("person", "web"))
    return {"projects": projects, "subprojects": subprojects, "goals": goals, "tasks": tasks, "coordinators": coordinators,
            "goal_done": goal_done}


def tab_key(tab: str | None) -> str:
    return (tab or "").split("/")[-1]


def repo_of(cwd: str | None) -> str:
    """The repo a folder belongs to, as subprojects name it: `frontend` or `acme/frontend`."""
    if not cwd or "/git/" not in cwd:
        return ""
    rest = cwd.split("/git/", 1)[1].split("/.claude/worktrees/")[0]
    return "/".join(rest.split("/")[:2])


def repo_by_folder(cwd: str | None, subprojects: list[Row]) -> Row | None:
    repo = repo_of(cwd)
    if not repo:
        return None
    names = lambda sub: sub.get("repo") or sub.get("name") or ""  # noqa: E731
    exact = next((sub for sub in subprojects if names(sub) == repo), None)
    return exact or next((sub for sub in subprojects if names(sub) == repo.split("/")[0]), None)


def place_agent(agent: Row, record: Row, tasks_by_tab: dict[str, Row], subprojects: list[Row]) -> tuple[str | None, str | None, Row | None]:
    """The agent's project, repo and task."""
    labels = labels_of(record)
    if labels.get(COORDINATOR):
        return labels[COORDINATOR], None, None
    task = tasks_by_tab.get(f"{agent['machine']}/{tab_key(labels.get('herdr.tab'))}") or tasks_by_tab.get(tab_key(labels.get("herdr.tab")))
    if task:
        return task["project_id"], task.get("subproject_id"), task
    sub = repo_by_folder(agent.get("cwd"), subprojects)
    moved = labels.get("herdr.project")
    if moved and (sub is None or sub["project_id"] != moved):
        return moved, None, None
    return (sub["project_id"], sub["id"], None) if sub else (None, None, None)


def assemble(snapshot: dict[str, list[Row]], agents: list[Row], records: list[Row]) -> dict[str, Any]:
    """Projects in board order with their agents; agents in no project go to `other`."""
    by_id = {record["id"]: record for record in records}
    tasks_by_tab: dict[str, Row] = {}
    for task in snapshot["tasks"]:
        if task.get("tab"):
            tasks_by_tab[task["tab"]] = task
            tasks_by_tab.setdefault(tab_key(task["tab"]), task)
    projects = {
        p["id"]: {**p, "goals": [], "tasks": [], "agents": [], "coordinator": None,
                  "repos": [{"id": s["id"], "name": s["name"]} for s in snapshot["subprojects"] if s["project_id"] == p["id"]]}
        for p in snapshot["projects"]
    }
    done = {row["goal_id"]: int(row["done"]) for row in snapshot.get("goal_done", [])}
    for goal in snapshot["goals"]:
        if goal["project_id"] in projects:
            projects[goal["project_id"]]["goals"].append({**goal, "done": done.get(goal["id"], 0)})
    for task in snapshot["tasks"]:
        if task["project_id"] in projects:
            projects[task["project_id"]]["tasks"].append(task)
    for row in snapshot["coordinators"]:
        if row["project_id"] in projects:
            projects[row["project_id"]]["coordinator"] = {"machine": row["machine"], "note": row.get("note"), "agent": None}
    other = []
    for agent in agents:
        project_id, repo_id, task = place_agent(agent, by_id.get(agent["id"], {}), tasks_by_tab, snapshot["subprojects"])
        entry = {**agent, "repo_id": repo_id, "task_id": task["id"] if task else None, "task_title": task["title"] if task else None}
        project = projects.get(project_id) if project_id else None
        if project is None:
            other.append(entry)
            continue
        project["agents"].append(entry)
        if labels_of(by_id.get(agent["id"])).get(COORDINATOR) and project["coordinator"] is not None:
            project["coordinator"]["agent"] = entry
    return {"projects": list(projects.values()), "other": other}


def coordinator_terminal(records: list[Row], project_id: str) -> Row | None:
    for record in records:
        if labels_of(record).get(COORDINATOR) == project_id and record.get("state") != "finished":
            return record
    return None
