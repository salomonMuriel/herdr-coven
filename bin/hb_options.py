"""Argument parsing shared by the coordinator's hb commands."""

from __future__ import annotations

from typing import Any

IMPORTANCE = ("urgent", "high", "normal", "low")
OPTIONS = {
    "--repo": "repo", "--after": "after", "--importance": "importance", "--on": "on", "--goal": "goal",
    "--title": "title", "--notes": "notes", "--review": "review", "--base": "base", "--model": "model",
}
FLAGS = {"--auto": "auto", "--yes": "yes", "--none": "none"}


def parse(args: list[str]) -> tuple[list[str], dict[str, Any]]:
    """Positional arguments, and the options given; --after repeats."""
    positional: list[str] = []
    options: dict[str, Any] = {"after": []}
    index = 0
    while index < len(args):
        if args[index] in FLAGS:
            options[FLAGS[args[index]]] = True
            index += 1
            continue
        name = OPTIONS.get(args[index])
        if name and index + 1 < len(args):
            value = args[index + 1]
            if name == "after":
                options["after"].append(value)
            else:
                options[name] = value
            index += 2
            continue
        positional.append(args[index])
        index += 1
    return positional, options


def one_of(board: Any, value: str, allowed: tuple[str, ...], label: str) -> str:
    if value not in allowed:
        board.fail(f"{label} is one of {', '.join(allowed)}")
    return value
