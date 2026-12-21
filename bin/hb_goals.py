"""A coordinator's goals: hb goal (add, edit, done, reopen, delete), hb file, and the goals hb board lists.

hb_coordinator calls these with its Board; this module never imports it back.
"""

from __future__ import annotations

from typing import Any

from hb_options import parse

DONE_GOAL_DAYS = 14


def active_goals(board: Any, project_id: str) -> list[dict[str, Any]]:
    return board.sql(
        "select g.id, g.title, (select count(*)::int from tasks t where t.goal_id = g.id and t.status <> 'done') as open"
        " from goals g where g.project_id = $1 and g.status = 'active' order by g.position, g.created_at",
        [project_id],
    )


def goal_id(board: Any, project_id: str, wanted: str | None) -> str | None:
    if not wanted or wanted == "none":
        return None
    rows = board.sql("select id from goals where id = $1 and project_id = $2", [wanted, project_id])
    if not rows:
        board.fail(f"no goal {wanted} in this project; hb board lists them")
    return rows[0]["id"]


def add_goal(board: Any, coordinator: dict[str, Any], args: list[str]) -> None:
    if not args or not args[0].strip():
        board.fail('usage: hb goal "<title>" [notes]')
    new = board.new_id()
    title, notes = args[0].strip(), " ".join(args[1:]).strip()
    board.write([(
        "insert into goals (id, project_id, title, notes, position)"
        " values ($1, $2, $3, $4, (select coalesce(max(position), -1) + 1 from goals where project_id = $2))",
        [new, coordinator["project_id"], title, notes],
    )], actor="coordinator")
    print(f"Added goal {title} ({new})")
    board.nudge()


def file_task(board: Any, coordinator: dict[str, Any], args: list[str]) -> None:
    if len(args) != 2:
        board.fail("usage: hb file ID GOAL")
    goal = goal_id(board, coordinator["project_id"], args[1])
    rows = board.write([("update tasks set goal_id = $3, updated_at = now() where id = $1 and project_id = $2 returning title",
                         [args[0], coordinator["project_id"], goal])], actor="coordinator")
    if not rows:
        board.fail(f"{args[0]} isn't a task of this project")
    print(f"Filed {args[0]} under {goal or 'no goal'}")
    board.nudge()


def done_goals(board: Any, project_id: str) -> list[dict[str, Any]]:
    return board.sql(
        "select id, title, to_char(done_at, 'YYYY-MM-DD') as done_on from goals"
        f" where project_id = $1 and status = 'done' and done_at > now() - interval '{DONE_GOAL_DAYS} days' order by done_at desc",
        [project_id],
    )


def project_goal(board: Any, project_id: str, wanted: str | None) -> dict[str, Any]:
    if not wanted:
        board.fail("name a goal id; hb board lists them")
    rows = board.sql("select id, title, status from goals where id = $1 and project_id = $2", [wanted, project_id])
    if not rows:
        board.fail(f"no goal {wanted} in this project; hb board lists them")
    return rows[0]


# The board's goal dialog: update("goals") in mods/projects/store.js sets done_at with the status.
def set_status(board: Any, coordinator: dict[str, Any], args: list[str], status: str) -> None:
    if len(args) != 1:
        board.fail(f"usage: hb goal {'done' if status == 'done' else 'reopen'} ID")
    goal = project_goal(board, coordinator["project_id"], args[0])
    if goal["status"] == status:
        print(f"{goal['title']} ({goal['id']}) is already {'done' if status == 'done' else 'active'}")
        return
    board.write([(
        "update goals set status = $2, done_at = case when $2 = 'done' then coalesce(done_at, now()) end, updated_at = now() where id = $1",
        [goal["id"], status],
    )], actor="coordinator")
    print(f"{'Marked done' if status == 'done' else 'Reopened'}: {goal['title']} ({goal['id']})")
    board.nudge()


def edit_goal(board: Any, coordinator: dict[str, Any], args: list[str]) -> None:
    positional, options = parse(args)
    fields = {key: options[key].strip() for key in ("title", "notes") if key in options}
    if len(positional) != 1 or not fields:
        board.fail('usage: hb goal edit ID [--title "<title>"] [--notes "<notes>"]')
    if "title" in fields and not fields["title"]:
        board.fail("a goal's title can't be empty")
    goal = project_goal(board, coordinator["project_id"], positional[0])
    sets = [f"{column} = ${index + 2}" for index, column in enumerate(fields)]
    board.write([(f"update goals set {', '.join(sets)}, updated_at = now() where id = $1", [goal["id"], *fields.values()])],
                actor="coordinator")
    print(f"Edited goal {fields.get('title', goal['title'])} ({goal['id']}): {', '.join(fields)}")
    board.nudge()


# Its tasks stay, under no goal (tasks.goal_id is "on delete set null").
def delete_goal(board: Any, coordinator: dict[str, Any], args: list[str]) -> None:
    if len(args) != 1:
        board.fail("usage: hb goal delete ID")
    goal = project_goal(board, coordinator["project_id"], args[0])
    board.write([("delete from goals where id = $1", [goal["id"]])], actor="coordinator")
    print(f"Deleted goal {goal['title']} ({goal['id']}); its tasks are under no goal now")
    board.nudge()


def goal_command(board: Any, coordinator: dict[str, Any], args: list[str]) -> None:
    verb, rest = (args[0], args[1:]) if args else ("", [])
    if verb == "edit":
        edit_goal(board, coordinator, rest)
    elif verb == "done":
        set_status(board, coordinator, rest, "done")
    elif verb == "reopen":
        set_status(board, coordinator, rest, "active")
    elif verb == "delete":
        delete_goal(board, coordinator, rest)
    else:
        add_goal(board, coordinator, args)
