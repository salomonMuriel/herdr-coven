# herdr-coven

Installing it? Follow `INSTALL.md` and check with `scripts/doctor`.

Several agents may work on this repo at once, on several machines, and all of them run inside
the Herdr app this repo customizes. `docs/reference.md` is the reference for how the system works:
when you change behaviour, update the section that describes it in the same commit.

- Work only in your task's worktree (`.claude/worktrees/<name>`). Don't switch branches
  in the main checkout.
- Don't edit `~/.config/herdr-app`, and don't deploy on your own. A deploy copies a checkout
  over the live app on every machine, so one from your branch wipes the other agents' work
  there.
- "Don't deploy" means don't *run* a deploy. Working on deploy code is normal work: edit
  `scripts/deploy`, `deploy-hub`, `deploy-standby` or `deploy-gateway`, test them
  (`bash -n`, a scratch clone), and mention them in notes, commits and summaries. Only
  running one against the live app, the hub or production waits for the person.
- When the person tells you in your session to deploy, do it: make sure your work is merged
  and pushed, then run `scripts/deploy` from the main checkout (`~/git/herdr-coven`, on
  `main`, after `git pull --ff-only`), never from your worktree. Report what the deploy
  printed.
- Nothing machine-specific goes in the repo: machine names, SSH targets, hosts, people and
  secrets come from `~/.config/herdr-board/config.json` (read by `bin/herdr_config.py`) and
  `~/.config/herdr-board/hub.toml`. `scripts/publish-coven` refuses to publish anything that
  names them.
- Check the mod with `herdr-app check <your worktree>/mods/projects` before you report done.
  Hub tests: `cd hub && uv run pytest`. Scripts: `bash -n` for shell.
- A schema change is a new idempotent numbered file in `schema/`, then
  `scripts/schema-snapshot` to update `schema/board.sql`; `scripts/migrate` applies it.
- When your task runs under free reign (your first message says so), finish by merging it
  yourself: rebase your branch on `origin/main`, resolve conflicts, run the check again,
  merge into `main` and push, then `hb done`. The next tasks wait for that merge. Don't
  deploy unless the person asks you to.
- A broken mod can take the Herdr window down. Avoid circular imports between mod files.
