# Coordinators' notes (hq)

A project's coordinator keeps what the project knows in a notes repo, one folder per
project. Optional: without it, a coordinator starts in the project's first repo and keeps
nothing between sessions.

## Set up

Make a git repo for the notes on each machine that runs coordinators, at `~/git/hq` or
wherever `hq` in the config points (a path under your home):

```sh
git init ~/git/hq      # or clone your notes repo there, and push it so machines share it
```

`scripts/doctor` checks it. A coordinator makes its project's folder on start: the
project's name in lowercase with dashes (`Acme Site` is `~/git/hq/acme-site`).

## What goes in a project's folder

The coordinator writes these as it works and commits each change, so a session can end at
any time and the next one carries on:

| File | Holds |
| --- | --- |
| `CLAUDE.md` | what the project is: goals, people, constraints, one paragraph per area |
| `foundation.md` | stack, data schema, architecture, auth, environments, deploy, verification |
| `areas/` | one file per area when a paragraph isn't enough |
| `decisions.md` | each decision, written when it is made |
| `specs/<slug>.md` | a spec per piece of work, with a `Status:` line (draft, approved, done) |
| `verify.md` | how a worker or reviewer checks work in this project |
| `now.md` | what is in flight right now; rewritten, not appended |

Claude Code loads the folder's `CLAUDE.md` and the repo's own top-level `CLAUDE.md`, so
put notes for every coordinator there. The hub's web page shows a project's specs and lets
you approve or comment on drafts. docs/reference.md, "Coordinator", has the rest.
