"""A coordinator's project: its repos (hb repo add|remove), its review default (hb review), and
the lookups the task commands share.

hb_coordinator calls these with its Board; this module never imports it back.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from hb_options import one_of

# The project dialog's names: a folder in ~/git, or "<group>/<repo>" one level down.
REPO_NAME = re.compile(r"^[A-Za-z0-9_-][A-Za-z0-9._-]*(/[A-Za-z0-9_-][A-Za-z0-9._-]*)?$")
GIT_HOME = Path.home() / "git"
REVIEW_KINDS = ("none", "person")
REPO_USAGE = "usage: hb repo add NAME | hb repo remove NAME"


def project_repos(board: Any, project_id: str) -> list[dict[str, Any]]:
    return board.sql("select id, name, repo from subprojects where project_id = $1 order by position, name", [project_id])


def repo_id(board: Any, project_id: str, name: str | None) -> str:
    repos = project_repos(board, project_id)
    if not repos:
        board.fail("the project has no repo")
    if not name:
        if len(repos) > 1:
            board.fail(f"pick a repo with --repo: {', '.join(r['name'] for r in repos)}")
        return repos[0]["id"]
    match = next((r for r in repos if name in (r["name"], r["id"], r["repo"])), None)
    if not match:
        board.fail(f"no repo {name}; the project has {', '.join(r['name'] for r in repos)}")
    return match["id"]


def project_task(board: Any, project_id: str, task_id: str | None) -> dict[str, Any]:
    if not task_id:
        board.fail("name a task id; hb board lists them")
    rows = board.sql(
        "select id, title, status, tab, subproject_id, goal_id from tasks where id = $1 and project_id = $2",
        [task_id, project_id],
    )
    if not rows:
        board.fail(f"{task_id} isn't a task of this project; hb board lists them")
    return rows[0]


# Mirrors projectDefault in mods/projects/review.js.
def review_default(board: Any, project_id: str) -> bool:
    rows = board.sql("select review_mode, code_review from projects where id = $1", [project_id])
    project = rows[0] if rows else {}
    return project.get("review_mode") != "free" or project.get("code_review") is True


def folder_exists(name: str) -> bool:
    folder = GIT_HOME / name
    if "/" in name:
        return (folder / ".git").exists()
    return folder.is_dir()


def add_repo(board: Any, coordinator: dict[str, Any], name: str) -> None:
    name = name.strip().strip("/")
    if not REPO_NAME.match(name):
        board.fail(f"{name} isn't a repo name: a folder in ~/git, or <group>/<repo>")
    project_id = coordinator["project_id"]
    if any(name == repo["repo"] for repo in project_repos(board, project_id)):
        board.fail(f"{name} is already one of the project's repos")
    if not folder_exists(name):
        board.fail(f"no repo {name} in {GIT_HOME} on this machine; hb repo add doesn't create repos")
    board.write([(
        "insert into subprojects (id, project_id, name, repo, paths, position)"
        " values ($1, $2, $3, $4, '{}'::jsonb, (select count(*) from subprojects where project_id = $2))",
        [board.new_id(), project_id, name.split("/")[-1], name],
    )], actor="coordinator")
    print(f"Added the repo {name} to {coordinator['project']}")
    board.nudge()


def remove_repo(board: Any, coordinator: dict[str, Any], name: str) -> None:
    project_id = coordinator["project_id"]
    repo = repo_id(board, project_id, name)
    open_tasks = board.sql(
        "select t.id, t.title from tasks t where t.status <> 'done' and (t.subproject_id = $1"
        " or exists (select 1 from task_repos r where r.task_id = t.id and r.subproject_id = $1)) order by t.position",
        [repo],
    )
    if open_tasks:
        listed = "\n".join(f"    {task['id']}  {task['title']}" for task in open_tasks)
        board.fail(f"{name} has open tasks; finish them or move them to another repo first:\n{listed}")
    board.write([("delete from subprojects where id = $1 and project_id = $2", [repo, project_id])], actor="coordinator")
    print(f"Removed the repo {name} from {coordinator['project']}")
    board.nudge()


def repo_command(board: Any, coordinator: dict[str, Any], args: list[str]) -> None:
    if len(args) != 2 or args[0] not in ("add", "remove"):
        board.fail(REPO_USAGE)
    if args[0] == "add":
        add_repo(board, coordinator, args[1])
        return
    remove_repo(board, coordinator, args[1])


# The project dialog's Review choice: projectReviewFields in mods/projects/review.js.
def set_review(board: Any, coordinator: dict[str, Any], args: list[str]) -> None:
    if len(args) != 1:
        board.fail("usage: hb review none|person")
    kind = one_of(board, args[0], REVIEW_KINDS, "review")
    board.write([(
        "update projects set review_mode = $2, code_review = false, updated_at = now() where id = $1",
        [coordinator["project_id"], "every" if kind == "person" else "free"],
    )], actor="coordinator")
    print(f"{coordinator['project']}: {'the person reviews every task' if kind == 'person' else 'free reign, no review'} by default")
    board.nudge()
