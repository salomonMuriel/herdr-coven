"""The Projects tab's rows, as the Herdr window's Overview draws them (mods/projects/overview.js):
one per project, its coordinator's state, question and last note, its agents, its tasks and its
active goals. Coordinators that need the person come first, then the most recent activity."""

from typing import Any

Row = dict[str, Any]

# Mirrors BLOCKED_PROMPT in mods/projects/overview.js.
BLOCKED_PROMPT = {"plan": "Plan needs approval", "question": "Has a question", "permission": "Needs permission"}
TASK_STATUSES = ("review", "doing", "todo")


def coordinator_state(agent: Row | None) -> str:
    if agent is None:
        return "none"
    if agent.get("need"):
        return "needs"
    return "working" if agent.get("state") == "working" else "idle"


def question_of(agent: Row | None, state: str) -> str | None:
    if agent is None or state != "needs":
        return None
    if agent.get("state") == "blocked":
        return BLOCKED_PROMPT.get(agent.get("ask") or "", "Blocked on a prompt")
    return agent.get("msg") or None


def agent_counts(agents: list[Row], coordinator: Row | None) -> dict[str, int]:
    counts = {"working": 0, "blocked": 0, "idle": 0, "total": 0}
    for agent in agents:
        if coordinator is not None and agent.get("id") == coordinator.get("id"):
            continue
        counts["total"] += 1
        if agent.get("state") == "working":
            counts["working"] += 1
        elif agent.get("state") == "blocked" or agent.get("need") == "blocked":
            counts["blocked"] += 1
        else:
            counts["idle"] += 1
    return counts


def task_counts(tasks: list[Row]) -> dict[str, int]:
    counts = dict.fromkeys(TASK_STATUSES, 0)
    for task in tasks:
        if task.get("status") in counts:
            counts[task["status"]] += 1
    return counts


def goal_counts(goals: list[Row], tasks: list[Row]) -> list[Row]:
    """Open counts every task not done (the snapshot holds no done ones); done comes with the goal."""
    return [
        {"id": goal["id"], "title": goal["title"],
         "open": sum(1 for t in tasks if t.get("goal_id") == goal["id"]), "done": int(goal.get("done") or 0)}
        for goal in goals
    ]


def last_activity(project: Row, now: int) -> int:
    if any(agent.get("state") == "working" for agent in project["agents"]):
        return now
    times = [task.get("updated_ms") for task in project["tasks"]] + [agent.get("status_ms") for agent in project["agents"]]
    return max((int(float(at)) for at in times if at), default=0)


def project_row(project: Row, now: int) -> Row:
    coordinator = project.get("coordinator") or {}
    agent = coordinator.get("agent")
    state = coordinator_state(agent)
    note = coordinator.get("note") if agent is not None else None
    return {
        "project_id": project["id"],
        "state": state,
        "question": question_of(agent, state),
        "note": note or None,
        "agents": agent_counts(project["agents"], agent),
        "tasks": task_counts(project["tasks"]),
        "goals": goal_counts(project["goals"], project["tasks"]),
        "activity_ms": last_activity(project, now),
    }


def project_rows(projects: list[Row], now: int) -> list[Row]:
    rows = [project_row(project, now) for project in projects]
    return sorted(rows, key=lambda row: (row["state"] != "needs", -row["activity_ms"]))
