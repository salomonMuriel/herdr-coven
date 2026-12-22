# herdr-coven

Projects, task boards and coordinators for Herdr. The sidebar groups your repos into projects and
lists the agent sessions in each, on every machine. Each project has a board of tasks that agents
work through in their own worktrees, and finished work waits for you to accept it or send it back.

![The Overview: finished work to accept or send back, then a row per project](preview.png)

## Install

Follow [INSTALL.md](https://github.com/salomonMuriel/herdr-coven/blob/main/INSTALL.md), or give it
to a coding agent. Copying `layouts/` and `mods/` is not enough: coven also needs a Postgres
database for the board, a config file, and the `hb` tools and Claude Code hooks that
`scripts/deploy` installs.

It runs on Linux and on macOS with Apple silicon. Your other layouts, mods and settings stay as
they are, and `ctrl-alt-shift-escape` goes back to Herdr's default layout.

## What's in it

- `layouts/projects-dracula.json`: the window, with the projects sidebar next to the sessions,
  Overview, Today and Board views.
- `mods/projects/`: the mod that draws them.
- A coordinator per project, if you want one: an agent that plans with you, splits the work into
  tasks, runs other agents on them and checks what they did.
- An optional always-on computer of yours (the hub) for phone alerts and a private web page to
  answer agents and accept work.

The [README](https://github.com/salomonMuriel/herdr-coven#readme) has more screenshots, and
[docs/reference.md](https://github.com/salomonMuriel/herdr-coven/blob/main/docs/reference.md)
describes how it all works.
