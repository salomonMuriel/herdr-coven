# herdr-coven

Herdr customization shared by every machine you work on: the `projects` mod, the
Dracula layout and theme, key bindings, the board's schema, agent tooling and
the hub service. `scripts/deploy` copies it into `~/.config/herdr-app` on each machine.
Installing it: [INSTALL.md](../INSTALL.md), checked with `scripts/doctor`. Released into the
public domain ([LICENSE](../LICENSE)).

## How it fits together

- **Herdr window** (one per machine, layout `projects-dracula`): the `projects` mod draws the sidebar (a rail of project marks, split by short rules into companies, clients and side projects, beside a project > repo > session tree; a project's mark shows its running agents and its tree row its session count, the row's `N open` counts its tasks that aren't Done and `N to accept` its tasks in Review you haven't accepted, and the sidebar's head shows `To accept: N` across every project, which opens the Overview at Waiting for you), the board, Today, the Overview, the top bar and each pane's header (the layout's pane frame names the `projects` mod; a pane header copy gets only `{pane, terminal}`, and every pane but a coordinator's gets a copy of Herdr's own `pane` header). Each window's leader pulls the board, starts run tasks for its own machine only, and cleans up after Done tasks on its own machine.
- **herdr-core (`hc`)** on each machine runs every terminal and agent; every window sees every machine's sessions.
- **Repos** live in `~/git/<repo>` on each machine unless a repo records its own folder. A repo grouped one folder down is named `<group>/<repo>` (`acme/frontend`), and the project dialog offers those next to the top-level folders. Typing a name that isn't a repo yet offers `Create <name>`: it runs `git init` in `~/git/<name>` on this machine and makes a private GitHub repo as its `origin`, owned by whoever owns the other repos in that group folder, or your account. A name without a group joins the group the project's repos share. Starting a session in a repo the machine doesn't have clones it there first, from the `origin` of a machine that has it (log: `~/.cache/herdr-coven/clone-<repo>.log`). An existing checkout is never pulled.
- **The board** lives in Postgres on the hub (projects, repos, tasks, dependencies, runs, history), with an optional standby on another machine (see Board database). Every machine reads and writes it over HTTPS on the tailnet. Dialogs and popups don't write to it themselves: Herdr cancels a closed overlay's requests after 250 ms, too soon for a round trip, so they queue their writes and starts in shared state and the sidebar's leader sends them. A dropped project logo is read in the dialog and queued the same way. Nothing reads the board on a timer. A window pulls when it starts, when it comes forward and after every write made on its machine, by the window itself or by `hb` and `scripts/task-cleanup` (which run `herdr-app do projects.wrote`). After such a write it also tells the other machines' windows to pull (`herdr-app do projects.pull` over ssh). A pull that was already under way fetches again so it can't bring back older rows. An archived project's repos, tasks, runs and coordinator stay out of pulls, so its sessions show as not in a project.
- **The hub** (`herdr-hub`) is the always-on part: the board's database, phone alerts (ntfy), the tailnet web page and approvals, the nightly cleanup, the board backup and the daily digest.
- **hq** (`~/git/hq`, its own repo) holds each project's notes, one folder per project, kept by its coordinator (see Coordinator).
- **This repo** is the only source of truth. Nothing is edited in `~/.config/herdr-app` directly: work is merged to `main` and `scripts/deploy` copies it to every machine (`scripts/deploy-hub` for the hub).

## Working day to day

1. Add tasks to a project's board (by hand, from GitHub issues, `hb add` from an agent, or the coordinator). Set importance, the repos it touches and what it waits on.
2. Click **Run this chain** on a To do card, or shift-click cards and **Run selected**. Pick the machine, agent, mode and review. Nothing starts without a click.
3. Each task gets its own worktree and an unattended agent (see below). It reports with `hb note` / `hb ask` / `hb done`, and checks its own work before `hb done` (see Checks).
4. Cards in **Review** wait for you; the agent's session stays open until the card is Done. Open it (its row in the sidebar), ask for a write-up of the changes and decisions if it hasn't given one, push back there, and click **Approve** when you're happy. Tasks downstream start as their dependencies reach Done and merge.
5. Deploy when you've reviewed: tell the reviewing agent "deploy it", or run `cd ~/git/herdr-coven && git pull --ff-only && scripts/deploy`. Finished sessions close and merged worktrees and Neon branches are removed on their own; `scripts/cleanup` lists what's left.

## Layout

- `mods/projects`, `layouts/projects-dracula.json`, `themes/dracula.json`, `PRODUCT.md`: copied as-is.
- `keys/projects-dracula.json`: key sections per platform (`macos`, `linux`), merged into each machine's `keys.json`. Other sections stay untouched.
- `bin/hb` and its modules (`bin/hb_*.py`): copied to `~/.local/bin/`. Task agents report with it: `hb done "<summary>"` moves the card to Review (or to Done when the task needs no review), `hb ask`, `hb note` and `hb add` (a new To do task, or a proposal to the coordinator in tasks it started). It finds the task through the terminal's `herdr.tab` label. `-h` or `--help` anywhere in the arguments (`hb done --help`) prints the usage and changes nothing.
- `bin/herdr-ask`: copied to `~/.local/bin/herdr-ask`. `scripts/merge_hooks.py` adds it to `~/.claude/settings.json` as Claude Code hooks next to the hooks already there, replacing only its own earlier entries.
- `bin/herdr-approve`: copied to `~/.local/bin/herdr-approve`. `scripts/merge_hooks.py` adds it as a PermissionRequest hook, so the hub's web page can answer Claude Code's permission prompts (see Approvals).
- `bin/herdr-resume`: copied to `~/.local/bin/herdr-resume`. `scripts/merge_hooks.py` adds it as SessionStart and SessionEnd hooks, which label the conversation a terminal holds (see Sessions after a restart).
- `bin/herdr-presence`: copied to `~/.local/bin/herdr-presence`. Prints whether this machine's Herdr window is in front and how long since the last keyboard or mouse input, for the hub's phone alerts.
- `bin/herdr_config.py`: copied to `~/.local/bin/` with `hb`. Reads the board config for `hb`, `herdr-approve` and every script (see Config).
- `scripts/task-cleanup`, `scripts/stop-worktree`, `scripts/handoff`: run by the window from `~/git/herdr-coven`, not copied.
- `scripts/nightly-cleanup`: run by the hub over ssh from `~/git/herdr-coven`, not copied.
- `schema/`: the board's migrations, numbered and idempotent, and `board.sql`, the whole board in one file for an empty database (`scripts/schema-snapshot` writes it from the migrations; `--check` says whether it is current). `scripts/migrate` applies the files the board hasn't recorded in `schema_migrations`, or `board.sql` to an empty database; `--baseline` records every file without running any, once, for a board made before `schema_migrations`. A standby follows on its own. Apply a migration before deploying the code that reads it, and one that drops columns after the code that stopped reading them is live.

## Goals and work items

The board shows a project by goal (Goals, the default) or as four columns (Columns), switched in its header; it keeps your last choice, for every project. Goals (`goals`, schema/0021) are the few outcomes a project works toward: New goal on the board, a goal's title to edit it or mark it done, Add task under it. The task dialog files a task under a goal, and the coordinator does with `hb goal`, `hb add --goal`, `hb edit --goal` and `hb file`; it edits, closes, reopens and deletes goals with `hb goal edit|done|reopen|delete`. The Goals view lists what waits for your review, then each active goal with its open tasks, then open tasks under no goal, then goals done lately.

An agent session in a project that started without a task gets a work item (`tasks.kind = 'work'`) once its agent has taken a turn and its tab has a title of its own (not just "Claude Code"). The work item keeps the tab's title as it changes, so the board shows all the work under way. Each window does this for its own machine's sessions, every 10 s (`mods/projects/work-items.js`). When the session has been gone for a minute the work item moves to Done with `Session closed`. Linking the session to another task (Link to a task, which stays on a work item's row) moves it to Done with `Session linked to another task`; so does a run's task that turns out to hold the same session. Work items are tasks like any other: file them under a goal, open them, or link them to a different session.

## Review

Each project picks who checks a task before it counts as done: None, Your review (the default), or Choose per task, where each card has a Needs my review switch. A task can override its project's choice in the task dialog. A sentence in the task's notes that waives review ("when you're done, just deploy to prod") turns review off for that task and shows on the card. The agent's first message says which applies, and `hb done` moves the card to Review when the task needs review, to Done when it doesn't. A project or task still set to code review (`projects.code_review`, `tasks.code_review`, schema/0012) counts as Your review; saving the project or task dialog, or flipping a card's Needs my review switch, clears it. A task still waiting In progress for a board code review (`code_review_state` queued or running) moves to Review when its machine's window starts (`stranded-reviews.js`); starting an agent on a task clears that state, so a task restarted by hand stays In progress. Tasks the coordinator adds (`hb add`) always need review, so they wait in Review for it.

## Checks

The board runs no checks of its own; each agent checks its own work, as the first message of every task tells it (`CHECKS_NOTE` in `unattended.js`, for runs and tasks started by hand). Checks cost time, memory and tokens, so the agent is economical:

- while building, no build, full suite, dev server or browser, and the tests for the files it changed only when it needs to know something;
- at the end, once, the repo's full checks (typecheck, lint, the whole suite, build) and `/code-review <level>`, with the level the task's notes name (medium when they name none), then it fixes what that finds;
- after a fix, only what the fix touches;
- for UI, one browser walk at the end, with screenshots at desktop and phone width, plus more visual checks when a skill it uses calls for them;
- a Docker container it starts is named `<worktree name>-<purpose>`.

## Tasks across repos

A task has its own repo (Repo in the task dialog) and can span others (Also in), one row each in `task_repos` (schema/0014). Each repo gets its own agent session and worktree, on the same branch name. Start agent on the card starts the next repo without one; starting a task in a repo it doesn't list adds that repo once the task has a session. Linking a session from another repo does the same. The card lists every repo and a chip per agent; the repo filter shows a task under each of its repos.

Runs and dependencies follow the task's own repo. Its agent's `hb done` moves the card. An agent in another repo reports its part: `hb ask` and `hb note` name the repo on the card, and `hb done` saves a note, or moves the card as usual when no agent works in the task's own repo. When the task is Done, each repo's session closes and its worktree is cleaned like the task's own, with the outcome on the card under the repo's name.

In Needs you, By task puts a task's agents under its title, each row named by its repo.

## Runs

Nothing starts by itself until you click Run. Run this chain (on a card) runs that task and every open task downstream of it; Run selected runs the cards you picked with shift-click or by clicking a column's header. The Run popup picks the machine, the agent, the mode and the review: each task's own, None or Your review (written onto the run's To do tasks; a waiver in a task's notes still turns off your review).

A run is a row in `runs` (schema/0009). Its tasks start as each becomes Ready: every task it waits on is Done. How a task reaches Done follows its review mode, so a run pauses at Review when you review. The board shows each active run as "Run: 7 of 12 done" with Stop run, which stops new starts and leaves running agents alone. A run ends when its last task is Done.

Starts from (in the task dialog, once a task waits on something): Main, once merged (the default) waits until each finished dependency's branch is in the default branch (an ancestor of it, a merged GitHub PR, or deleted). The branch it waits on starts the new worktree from the one unmerged dependency branch in the same repo on the same machine. When nobody reviews a task that others wait on from main, its agent is told to merge before `hb done`.

The leader of each window starts only tasks of runs on its own machine. Each start is claimed in Neon under an advisory lock, and only while the task is still To do, its run is still active, it waits on nothing open and has a slot: `hosts.<machine>.slots` in the board config (2 when unset) and 2 per repo. A slot is held by a task In progress that a run started (its last move out of To do was a run's claim, in `task_events`), whatever that run's status now: a stopped run's agents keep working. Tasks in Review, work items and tasks you start yourself don't count. The default and the per-repo count live in `mods/projects/chain.js`, which `hb` reads from the deployed mod. Tasks over the limit wait and the card says why: a full machine or repo shows on every machine, an unmerged branch only in the window of the run's machine. While a run has To do or In progress tasks on a machine, that window tries every minute to start what is Ready from its last pull, reading merges from git and touching Neon only to claim a task. A finished task's `hb done` makes it pull, and a run started from another machine tells it to pull. A start that fails moves the task back to To do, out of its run, with the reason on the card.

A run's session opens behind what the window shows: its tab is added last in the repo's space (or a new space) and the tab in front stays. Sessions you start yourself (New session, Start agent, Coordinator) open in front.

## Unattended runs

Agents a run starts can't wait for answers. `mods/projects/unattended.js` starts Claude Code with `mods/projects/agent/run_guard.py` as a PreToolUse hook (`--settings`), and the first message tells the agent to decide instead of asking: make the reasonable call, note it with `hb note`, list assumptions in `hb done`. The guard allows every call that can be undone and stays off production and shared state, so nothing stops at a permission prompt; what is left to the agent's judgement is in its brief (it doesn't change code in another project's or task's folder, and proposes that with `hb add`). It refuses, with a reason:

- production deploys (`scripts/deploy`, `deploy-hub`, `deploy-standby`, `deploy-gateway`, `move-checkout`, `migrate`, `board-failover`, `vercel --prod`, `--target production`, `promote` or `rollback`, `netlify deploy --prod`, `fly deploy`, `railway up`, also inside `bash -c`, behind wrappers like `sudo`, `npx`, `timeout` and over `ssh`). Preview deploys pass.
- force pushes, and `checkout`, `switch`, `reset`, `clean`, `stash` or `rebase` in the main checkout (reached by `cd`, `-C`, `--git-dir`/`--work-tree` or `GIT_DIR`/`GIT_WORK_TREE`). `reset --hard` and `clean -f` anywhere but a task worktree.
- destructive SQL (`drop table|database|schema`, `truncate table`)
- deleting, resetting or restoring a production Neon branch (the project's default or a protected branch; `agent/guard_neon.py` asks `neonctl branches get`, and refuses when that can't run), `branches set-default`, and deleting other Neon resources
- `drizzle-kit push|migrate` (also `--config x push`, `push:pg`) unless every database URL it may use is localhost or an endpoint on a Neon branch that isn't production: `--url`, assignments in the call (also inside `bash -c`), env files it loads (`source`, `dotenv -e`), and, when the call sets no URL itself, `.env.local`/`.env` in the folder it runs in and the environment. Endpoints come from each project's endpoint and branch listings in the Neon API with neonctl's login, cached 10 minutes in `~/.cache/herdr-coven/neon-endpoints.json` and fetched again for an endpoint the cache lacks; a host it can't clear is refused, as is drizzle over `ssh`.
- the board's `herdr-*` containers and containers on another machine (`ssh`, `-H`, `--context`, `DOCKER_HOST`): `docker stop|rm|restart|kill` of them, or naming them by a list from `docker ps` or `xargs`, and `docker compose` changes whose project is `herdr*` or whose compose file names a `herdr` service or container (`agent/guard_docker.py`). An agent's own containers start, stop and restart freely, including ones named after its worktree when that name starts with `herdr` (`<worktree>-postgres`); `herdr-db`, `herdr-sql`, `herdr-ntfy`, `herdr-hub` and the standby's stay refused.
- writes to `~/.config/herdr-app`, `~/.config/herdr-board`, `~/.config/gh`, `~/.claude`, `~/.ssh`, by any tool, and `rm -r` of those, of `~` or anything holding it, or of the main checkout, also through a glob (`~/*`) or a `cd` first; a target with a `$` it can't expand is refused
- stopping other sessions (`hc kill|interrupt`, `herdr-app do tab.close|space.close|terminal.kill`), and `AskUserQuestion` (answered with "decide and note it"). A coordinator may stop the sessions of its own project's tasks: the target's tab, from `hc get` (a helper's parent chain leads to it) or the tab id given, must be the tab of a task or task part in the project of the coordinator in this terminal's tab, read from the board (`agent/guard_sessions.py`). Its own session, another project's, `space.close`, a `tab.close` without an id and any target it can't place stay refused.

`sudo`, `curl | sh`, `git branch -D`, and writes and recursive deletes elsewhere outside the worktree pass. `cd X && git …` and `git -C X …` are judged by the same folder (`agent/guard_folders.py`); after a `cd` it can't follow (a `;`, a subshell), every folder the call named counts. A refused call with several commands says none of it ran.

It judges what a command runs (`agent/guard_shell.py` parses each simple command; tests in `agent/test_run_guard.py`, `python3 -m unittest discover -s mods/projects/agent`), never words in notes, commit messages or heredocs, so mentioning or editing deploy code is fine. Agents you start by hand don't get the guard.

Claude Code starts in Auto or Plan mode (`--permission-mode`), picked in the Run popup (`runs.permission_mode`, schema/0019) and in the start popup; both remember the last pick. In a Plan run the guard leaves `ExitPlanMode` and file edits to Claude Code, so the agent plans read-only and the card shows `plan needs approval` until you approve the plan in its session. After that it runs unattended as usual. A coordinator's `hb start` starts in Plan mode, or Auto with `--auto`. `hb start <id>... --model <model>` starts those agents on that model (`claude --model`, `runs.model`, schema/0023), for those sessions only: the machine's default stays as it was, and a resumed session keeps the flag. Without it, and for runs from the window, agents start on the machine's default model.

## Coordinator

A project can have one coordinator: a Claude Code session that writes specs with you, splits them into tasks, starts agents on them, keeps them on track and brings back finished work. It never writes code. **Coordinator** on the project's row (on hover) or its panel, or `cmd-shift-o` on macOS (`ctrl-alt-o` on Linux) for the current project, opens it on this machine, records its tab in `coordinators` (schema/0018) and pins its row at the top of the project. With one already open, the shortcut goes to it.

Coordinators share one colour, Dracula orange (`#ffb86c`), and each shows its project's logo (the rail mark's image, else its emoji or initials) in an orange ring. Its sidebar row and its Needs you row in Today show the ringed logo and an orange name. Its tab is named `◆ <project>`: set when it starts, and kept by the watch every 10 s, so a renamed project or an older tab follows. Its pane's header is an orange band with the logo and `Coordinator · <project>`. Herdr sets the pane frame's border per layout, not per pane, so the frame keeps the theme's colour. The project's rail mark gets an orange dot while the coordinator needs you (blocked, or asking with `hb ask`, unless seen or snoozed as in Needs you), and while the project has work in Review waiting for your accept. The mark's bottom-left count is the project's running agents: live agent sessions other than the coordinator, shells left out.

### Notes in hq

It works from the project's folder in the hq repo, `~/git/hq/<project>` (the project's name in lowercase, with dashes), made on start when `~/git/hq` is a git checkout on that machine. `hq` in the board config moves the repo to another folder under the home (`git/hq` unless set); docs/hq.md has the convention. Claude Code loads the folder's `CLAUDE.md` and hq's own. The folder holds what the project knows across sessions, kept by the coordinator: `CLAUDE.md` (what the project is, goals, people, constraints, one paragraph per area), `foundation.md` (stack, data schema, architecture, auth, environments, deploy, verification), `areas/`, `decisions.md`, `specs/<slug>.md`, `verify.md` and `now.md` (what is in flight right now: tasks and what each waits on, plans approved with changes, promises, questions waiting on you, checks due after a deploy; rewritten, not appended). The brief has it write through: a decision into `decisions.md` when it is made, a spec change into the spec when agreed, a change in flight into `now.md` at once, each committed, so a session can end at any time. Without hq on the machine it starts in the main checkout of the project's first repo checked out there, and has no notes.

### How work goes

1. You bring work and the coordinator asks detailed questions, in batches, until the spec in `specs/` leaves nothing to guess; you approve it. A foundation spec (a new project, or a big new piece) covers the technical ground in detail, and you also approve the first plans built from it. Its first session in a project without `foundation.md` drafts one from the code and the production schema for you to review.
2. It splits the spec into tasks (`hb add`), grouping related small fixes into one, and names the `/code-review` level (low, medium or high) in each task's notes. It starts them with `hb start`: in Plan mode when a plan is worth it, `--auto` for small tasks. Once a plan waits for 15 seconds the coordinator is told, reads it, checks it against the spec and answers the prompt itself. Anything touching the foundation (schema changes, new dependencies or services, auth, production data) comes to you.
3. Workers' questions and follow-up ideas go to the coordinator. It answers what it can and passes on the rest with `hb ask`.
4. A finished task moves to Review, where the coordinator checks it against the spec's acceptance criteria following `verify.md` and sends fixes back, at most 3 rounds before it asks you. Workers report how they checked their work: `hb done "<summary>" --verified live-ui|tests|types-only|none --concerns "…" --followups "…"`.
5. It brings you the finished task with `hb ask <id> "<summary>"`, so it shows in Needs you and notifies you (a chat message comes in addition): what was built, the preview, how it was verified, the decisions made. When you accept it in its chat, the Overview or the web page, `hb accept <id>` tells the agent to merge and push, and its next `hb done` moves the card to Done past review (`tasks.accepted_at`, schema/0020). Production deploys stay yours: it runs the repo's deploy script only after you accept and tell it to.

### Rotation

A coordinator is a role, not a conversation: each session is a shift, and the next one starts from the notes, `now.md`, the previous shift's dialogue and `hb board`. The brief also tells it to keep context small (only what it needs from a worker's screen, subagents for big reads and for searching earlier shifts' transcripts, which stay in `~/.claude/projects/`, diffs by `--stat`).

- When the coordinator's context reaches 75% (the footer reading `state-line.js` takes), the window waits for a quiet moment: the coordinator idle, its input empty, and nothing you said to it for 10 minutes (`herdr-ask prompt` stamps `herdr.person.at` on a coordinator's terminal, and the watch does for each answer from the web page). Then it sends, with the pass's other messages, `[board] Your context is at N%. Update now.md, commit, then run hb rotate.` once per episode, recorded in `herdr.rotate.asked`; the episode ends when the context reads below 75% again. Unanswered for 15 minutes, the request becomes one of its items and is reminded like one (`coordinator-rotation.js`, tested).
- `hb rotate` (also when you say "rotate", at any context level) refuses unless `now.md` in `~/git/hq/<project>` was committed in the last 10 minutes, then labels its terminal `herdr.rotate=<epoch ms>:<session id>`. Once that turn ends and the input is empty, the window sends `/clear`, then the brief again, prefixed `[board]` and telling it to carry on from `now.md` (`coordinator-rotate.js`). If you spoke to it after `hb rotate`, the window calls the rotation off and tells it to put that in `now.md` and run `hb rotate` again. Messages wait meanwhile. What is still open, and the events sent while its last turn worked, go to the new session as new. `/clear` gives the conversation a new id, so the label stops counting even if removing it fails.
- The terminal stays the same, so the tab, its pin, its labels and its workers' links don't change; `herdr-resume` picks up the new conversation id. A coordinator without a notes folder (no hq on its machine) is never asked, and `hb rotate` says why it can't run.
- Each new shift also reads the last one's dialogue. Before `/clear`, and before a coordinator starts from its notes folder, `agent/last_shift.py` (no model) reads the previous transcript in `~/.claude/projects/<notes folder's path>/` (the session named in `herdr.rotate`, or the newest when that one has no file there) and writes `~/.cache/herdr-coven/last-shift/<project>.md`. A fresh start runs it on the machine in the project's `coordinators` row, where the last shift ran, and copies the file over when that is another machine. `--since` keeps it from reading a transcript last written before that shift was last seen (the `herdr.rotate` time, or the row's `started_at` or last `hb note`, with a minute's slack for clock drift). When the dialogue can't be read (that machine offline, no such transcript), no file is left and the brief says so. The file holds your typed messages in full and the coordinator's replies, in order under `**<person>:**` (`person` in the board config, `You` unless set) and `**Coordinator:**`. Tool calls and results, `[board]` and `[watch]` prompts, messages from other terminals, task notifications, board batches you pasted, system reminders, the brief and subagent sidechains are left out (tested in `agent/test_last_shift.py`). The brief says to read the notes, `now.md`, that file when it exists, then `hb board`.

### Guard and commands

The run guard runs in `--coordinator` mode for it (`agent/coordinator_guard.py`): the worker's refusals, except that it may run `scripts/deploy`, `deploy-hub` and `migrate` (you let it deploy once you accept), plus SQL writes aimed at the board (its config file, host or connection string; change the board with `hb`). `AskUserQuestion` is refused in favour of `hb ask`. Edits, git anywhere, installs and PR merges pass; the brief keeps it off code (code goes to a task), keeps production data writes to when you ask in its chat, and has it note in the project's `CLAUDE.md` which repos deploy production on merge and say so in those tasks' briefs, so their workers report "merged, deploys production".

In its terminal `hb` has its own commands (`bin/hb_coordinator.py`):

- `hb board`: the project's tasks with ids, repos, what each waits on, its agent's terminal and status and its last report, its active goals and those done in the last 14 days, its active runs, plus the slots in use (`Slots: unknown` when it can't read the deployed `chain.js`).
- `hb add "<title>" "<notes>" --repo <repo> [--after <id>] [--importance <level>] [--goal <id>]`: a To do task, waiting on `--after`.
- `hb edit <id> [--title] [--notes] [--importance] [--repo] [--goal <id>|none] [--review none|person] [--base main|stack]`: changes only the fields given, with the task dialog's columns (`--review` stores no override when it matches the project's default; `--repo` takes one of the project's repos and is refused once the task has a session). Title and notes edits leave a review waiver as it was: the waiver comes from the person's own text.
- `hb after <id> <dep>...` or `hb after <id> --none`: replaces what the task waits on, refusing another project's task or a dependency that would make a cycle.
- `hb move <id> todo|doing|review [--yes]`: the card to the end of that column. `done` is refused in favour of `hb complete`. Back to To do with open sessions prints them and changes nothing; `--yes` moves it and leaves them open, as a drag does.
- `hb restore <id>`: a deleted task from its `deleted` event, the same queries as History's Restore: its row without a session, and its dependencies on tasks that still exist (a repo or goal removed since comes back empty).
- `hb stop-run <run>`: the run starts no more tasks, as Stop run does; started ones go on.
- `hb start <id>... [--on <machine>] [--auto]`: a run of those tasks (`runs.started_by = 'coordinator'`) on its own machine or `--on`, in Plan mode unless `--auto`, with each task's own review. The window of that machine starts them like any run, within the slots (each machine's from the config, 2 per repo); `hb` tells that window to pull now.
- `hb tell <id> "<message>"`: `hc send` to the task's agent; to a working agent it says Claude Code queues the message until the agent's next step. A blocked agent's message is held instead, as a `herdr.held.<epoch µs>` label on its terminal, and the window of the agent's machine sends each one whole, oldest first, once the agent is idle, done or working (never to a terminal whose agent exited), then takes the label off (`held-messages.js`). A held message doesn't count as acting on the task, so its blocked item stays open.
- `hb accept <id>`: a task in Review you accepted: its agent merges, pushes and finishes it.

Both record the task in the coordinator terminal's `herdr.coordinator.acted` label (JSON, task id to `acted` and `told` times, newest 100), which closes its open items (see What it hears).
- `hb complete <id>... ["<note>"] [--yes]`: moves tasks to Done, with the note as their report. The note is the last argument when it isn't a bare lowercase word (that reads as an id), so a mistyped id fails instead of becoming the note. Their sessions then close as any Done task's do. A task with a working or blocked agent prints the sessions and agents and changes nothing; with `--yes` it moves to Done and `herdr-app do projects.coordinator-close-<id>` has this machine's window stop the agents and close the sessions at once.
- `hb delete <id>... [--yes]`: deletes tasks through this machine's window (`herdr-app do projects.coordinator-delete-<id>`), the same path as the task dialog's Delete, and waits up to 20 s to say they are gone. A task with open sessions prints them with their working or blocked agents and changes nothing; `--yes` (`coordinator-delete-yes-<id>`) lets the window close them first. `hb` sees a session by its agent terminal (`hc ls`), on either machine; without `--yes` the window also refuses a task it sees a session for, and `hb` says so. A task the window doesn't load (Done over 30 days ago) is deleted as is.

Both take several ids, work on work items too, write as `coordinator`, and skip an unknown id or another project's with a message (exit 1). The brief says to use them only when you ask for it in its chat.
- `hb ask [<id>...] "<question>"`: labels its terminal `herdr.coordinator.ask` and `herdr.coordinator.asked`. The row and Needs you show the question until you answer: the next prompt in that terminal that the board didn't send runs `herdr-ask prompt`, which clears both labels. Leading arguments that are the project's task ids name the tasks it is about; they get an `acted` time in `herdr.coordinator.acted`, so the board stops reminding the coordinator of them while they wait on you.
- `hb note "<text>"`: the row's grey line when the agent says nothing itself.
- `hb rotate`: ends the shift once `now.md` is committed (see Rotation).
- `hb goal edit <id> [--title] [--notes]`, `hb goal done <id>`, `hb goal reopen <id>`, `hb goal delete <id>`: what the goal dialog does; a deleted goal's tasks stay, under no goal (`goal_id` is `on delete set null`).
- `hb repo add <name>`: one of the project's repos, named as the project dialog stores it (a folder in `~/git`, or `<group>/<repo>` with a `.git`), which has to exist on this machine; it doesn't create repos. `hb repo remove <name>` refuses a repo that a task not yet Done works in.
- `hb review none|person`: the project's review default, as the project dialog's Review sets it.

Every one of them takes only the coordinator's own project's ids, fails on another or an unknown one with a message and no change, and writes as `coordinator`, so History shows its task changes and Undo or Restore works on them. Goals, repos and the review default have no history, as with the window's own changes. The brief says to delete tasks or goals and change the review default or a task's review (`hb edit --review`) only when you ask for it in its chat; the rest is part of its work.

A worker's `hb add` in a task the coordinator started (an active run with `started_by = 'coordinator'`, while the project has a coordinator) while its coordinator's session is live becomes a report event of its task in `task_events`, `Proposes follow-up: <title>: <notes>`, instead of a card. The card's own report stays, and the window passes the proposal on. The board only gets work the coordinator chose.

### What it hears

Every 10 s the window of the coordinator's machine labels its terminal `herdr.coordinator=<project>` and `herdr.watch.at=<epoch ms>` (the hub watches that stamp), and each worker of its runs `herdr.coordinated=<project>`. Then it nudges idle workers and sends the coordinator, prefixed `[board]`, what happened and what still waits on it.

What happened is told once (`coordinator-events.js`):

- a worker finished with `hb done` and its task is Done, with its report;
- a worker proposes follow-up work (`hb add`);
- you typed to a worker yourself, so it doesn't steer on stale assumptions.
- you answered on the web page (Accept, Send back, a spec's Approve or Comment), left as a `herdr.board.web.<epoch ns>` label on the coordinator's terminal; the watch queues the line, then removes the label.

What waits on the coordinator is worked out again on every pass from the board and the terminals (`coordinator-items.js`), so a lost message or a restarted window can't drop it:

- a worker asked (`hb ask`), until you or the coordinator answer it; a failed start, while the task is still To do;
- a task finished with `hb done` and waits in Review;
- a plan waits for approval for 15 s;
- a worker sits blocked on another prompt for 2 minutes. For a permission prompt the first message carries the call it waits on, its tool, description and whole input (cut at 6,000 characters with the transcript's path), which `agent/pending_call.py` reads from the worker's session log on its machine: a queued message or a long dialog can hide it on screen. Reminders leave the call out;
- a worker is still idle 10 minutes after the board nudged it.
- its own request to rotate, 15 minutes after it went unanswered (see Rotation).

Asks and Review come from the coordinator's workers and from tasks with no session; a session you run yourself in the project stays with you.

The waits count from when the worker's status last changed (`status-times.js`). Herdr's terminal list leaves that time out, so the window takes it from Herdr's agent list while that shows the same status, or else counts from the pass that first saw the status, a new turn or a new prompt. Done and idle count as one stretch, so looking at a finished agent doesn't restart it. A time first seen after the window starts is only a lower bound, so it doesn't count as a worker carrying on past its `hb ask`.

An item closes when its condition clears, or once the coordinator runs `hb tell`, `hb accept` or `hb ask <id>` on its task after it opened (`herdr.coordinator.acted`). A new item is sent at once. Items still open come back together in one `[board] Still open:` message 10 minutes after they were first sent, then every 30 minutes, never while the coordinator is working; with nothing open nothing is sent. The window keeps what it sent in memory, so after a restart it sends what is open once more.

A worker In progress that sits at its prompt for 10 minutes, without a nudge since its last report and not waiting on an answer to an `hb ask` that ended its turn, gets one message: `[board] You stopped without reporting. If you're finished, hb done; if you're stuck, hb ask; otherwise carry on.` The window labels it `herdr.nudged.at=<epoch ms>`. If its last lines show Claude Code's usage limit notice, the nudge waits until a session's footer shows the account's 5h usage below 100% after the notice was seen (the reading the sidebar footer shows, `state-line.js`); an idle screen keeps the notice after the reset, so the screen isn't read again. When the limit is over and Claude Code shows `Usage limit has reset · enter to continue` (a Mac that slept through the reset), the window of the agent's machine presses Enter once (`limit-reset.js`, every 30 seconds): for an open task's agent or a coordinator not working, it reads the screen and, on the prompt, presses Enter once per status stretch, labels the terminal `herdr.limit.continued.at=<epoch ms>` and notes it on the card (`Usage limit reset: the board pressed Enter to continue`), unless the card holds a question. Still idle 10 minutes after the nudge, with no report since, it becomes the coordinator's item. The pure logic is tested with `node --test tests/projects/*.test.js` (Node 25 doesn't take the bare folder).

For the last, `herdr-ask prompt` keeps your last 3 prompts to a coordinated worker in its `herdr.person.said` label, and the window passes each on once. The task's first prompt (its brief) isn't passed on, nor anything you didn't type: text that starts with `[board]` or `[coordinator]` (`hb tell` and `hb accept` add the prefix once), text another terminal sent with `hc send` (`<hc from=…>`), Claude Code's `<task-notification>`s and subagent hand-backs, also when they arrive wrapped in a paste.

The window is the only sender. Every `hc` call it makes has a timeout, so one that hangs can't stop later passes. An error in one coordinator's pass doesn't stop the others: the window shows it with the project's name, and that coordinator's messages stay queued for the next pass. Messages to the coordinator wait while it is blocked, and while its input box holds text you typed (`coordinator-draft.js`), until it is sent or cleared. `hc read` gives the screen as plain text, where Claude Code's grey placeholder and prompt suggestions look like typed text; when the text shows something in the box, the window takes one styled paint of the terminal (`agent/first_paint.py`: `hc attach` at the terminal's own size, then detach) and counts only text that isn't drawn grey (dim, or a grey foreground). While the coordinator works, the text alone decides: Claude Code shows no suggestion then. Coordinators also start with prompt suggestions off. After 5 minutes of holding, the window tells you once that the coordinator's messages are waiting. A window starting with nothing remembered takes past events as seen. It works from the last pull, which its workers' `hb` reports bring in.

While the coordinator is live, its workers stay out of Needs you, the web page and phone alerts, and their cards don't say `waiting on you`; the coordinator itself shows there only when blocked or asking, and a turn it ends with `hb ask` pushes `Asks: <question>`. With the coordinator's session closed, its workers count as usual.

## History

Every change to a task lands in `task_events` (schema/0013), written by a trigger on `tasks`, so nothing that writes the board can skip it: created, moved between columns, agent started (the task got a session), report (`hb done`, `ask`, `note`), edited (title, notes, importance, repo, review, code review, start branch) and deleted. Reordering inside a column and the cleanup line aren't logged. Each row says who and from where: `person` (the window, or `web` for the web page), `agent` (`hb`), `run` (a run's starts), `coordinator` (its `hb`), `review` (a code review's verdict, in older events) or `herdr` (the window on its own, like the folder trust flag). A writer says so with `set_config('herdr.actor', …, true)` and `set_config('herdr.machine', …, true)` in the same transaction; one that doesn't shows as Someone.

The task dialog lists the card's history under its buttons, and History on the board lists the project's last 100 changes. A coordinator restores a deleted task with `hb restore <id>`. A move or an edit has Undo while the task still holds what it set. Delete in the task dialog deletes a task with no open session at once. With open sessions it first lists them (repo, machine) and which agents are working or blocked; Close sessions and delete stops those agents, ends their helpers and closes every session of the task, in its own repo and its other repos, on either machine (an offline machine's tab closes once it answers). The row is deleted only after the sessions are gone (`mods/projects/delete-task.js`, which keeps the list in shared state across restarts): until then every window still links them to the task, so none becomes a work item. Then `scripts/stop-worktree` stops what the task left running in its worktrees. A deleted task's row keeps the whole task and its dependencies, and Restore brings it back with them, without sessions. `eventsSince(at)` in `mods/projects/history.js` reads the changes since a moment, oldest first.

## GitHub issues

Issues on the board lists each repo's open issues (`gh issue list`, asked on the first machine that has the repo checked out). A click on an issue imports it into To do as a task with the issue's title and body, linked by `issue_url` (schema/0015, one task per issue per project); Import N takes every issue of a repo not yet on the board. Clicking an issue that is already a task opens it, or goes to its agent when one is working on it. The card shows `#123` and the task dialog links the issue.

Starting an agent on one names the worktree `issue-<number>-<slug>` (branch `worktree-issue-<number>-<slug>`), and its first message names the issue. When the task reaches Done, by `hb done` or by hand, the window of its machine (either window when it never ran) comments on the issue with the agent's summary and the branch: `gh issue comment`, claimed in `issue_commented_at` so it posts once. A failed comment is retried every 10 minutes. The issue stays open; closing it is left to the PR or to you.

## Folder trust

Claude Code stops at "Do you trust the files in this folder?" before its first turn in a folder it doesn't trust. It counts a worktree as trusted when the repo's main checkout is (`projects["<main checkout>"].hasTrustDialogAccepted` in `~/.claude.json`), so a task's worktree in a trusted repo opens straight into its first turn and nothing is written. Starting a Claude Code task in a repo that isn't trusted on that machine starts it as usual and the card asks "Waiting for folder trust". Accepting the prompt once in any of the repo's worktrees trusts the whole repo.

Each window also watches its own machine's task agents: one still on turn 0 two minutes after it appeared, not working, with the prompt at the bottom of its screen gets the same card. The card clears once the prompt is gone.

## Scratch sessions

For one-off scripts outside every project: the terminal button in the sidebar's head, `cmd-shift-n` on macOS (`ctrl-alt-s` on Linux), or + on the rail's Not in a project mark. Pick the machine, mode and agent as in New session. Each one starts in a new folder, `~/git/scratch/<date>-<time>` on that machine, in a Scratch space, with the folder's name as the tab's. The folder stays after the session closes. Under `~/git` it inherits that folder's Claude Code trust, so no trust prompt. The sessions show under Not in a project; Add to a project files one like any other.

## Session rows

A session sits under the project whose repo holds its folder. Drag its row onto another project's row, or onto its mark in the rail, to move it there: it lands under that project's copy of the repo, or loose in the project when it has none. The choice is the terminal label `herdr.project=<project id>`, so every window agrees; dragging it back to its repo's project, or Back to <project> (Take out of the project for a folder no project has) in its menu, removes the label. Letting go anywhere but a project cancels. Move to another project in its menu does the same, picking the project from a list. Sessions linked to a task follow the task, and the coordinator stays with its project, so neither drags.

Close session on a session whose machine is offline hides the row at once and closes the tab when that machine is reachable again. A tab that is gone by then is dropped from the list.

A session working in a git worktree (its folder is under `.claude/worktrees/<name>`) shows the worktree's name after its title.

The sidebar follows the session you move to, however you got there (a row, a notification, `agent.next`, Today, a link from the web page). When the rail shows a project or Not in a project, it switches to the session's project, or to Not in a project for a session outside every project; when it shows All, it stays. The session's project unfolds in the tree, and its row scrolls into view, selected. A rail mark you clicked in the last 5 seconds holds. After that your own scrolling and folding stay until you move to another session (`skins/sidebars/follow.js`, the rule in `follow-rule.js`).

### Sessions after a restart

When a machine loses power or Claude Code dies, herdr-core keeps the terminal and its labels but puts a shell where Claude Code was. The window puts the conversation back. While Claude Code runs, `herdr-resume record` (SessionStart) labels its terminal `herdr.claude-session=<id>`, and the window copies its launch flags into `herdr.claude-argv`, leaving out the first message. A clean exit runs `herdr-resume forget` (SessionEnd), which removes the session label; `/clear` and `/resume` keep it for the next session. Every 5 seconds each window looks at its own machine's terminals: one showing a shell with a session label gets `claude <flags> --resume <id>` typed into it, and `herdr.claude-resumed=<id>` so a resume that fails isn't typed again. The tab keeps its address, so its card, row and coordinator pin still point at it. The turn that was under way when the machine went down is lost, as are files it was halfway through writing.

An agent's row has a grey second line: what the agent says it is doing (its own status message), then badges. They stay grey unless you have something to do:

- Importance: `urgent` or `high`, from the linked task.
- Scheduled: when a Claude Code session's last `ScheduleWakeup` fires (a clock and `12m`), read from its transcript while it isn't working. A prompt written after the call clears it.
- PR and CI: the open pull request for the session's branch, `#123` with a check, a cross or a ring while CI runs. Red when CI fails, orange on conflicts or changes requested. Each repo asks `gh pr list` at most every 5 minutes, on this machine when it has the repo.
- `plan` while in plan mode, pink while the plan waits for approval.
- Context: a bar and its percent, orange past 70%, red past 85%.

A session that isn't an agent gets the line when it has a badge. Badges only have tooltips. Mode, context and the account's 5h/7d usage come from the footer its status line draws (`hc read <t> --lines 0`), read again when its status or turn changes and every 20 s while it works on screen. When the footer has no context figure, a Claude Code session falls back to the token count of its last reply in the transcript, as long as only one transcript in that folder is live; otherwise the row shows `–`. The usage shows once, in the sidebar footer.

When an agent is blocked on a prompt, its row and card say what it waits on: `plan needs approval`, `has a question` or `needs permission`. Claude Code's PermissionRequest hook runs `herdr-ask set`, which labels the terminal `herdr.ask=plan|question|permission` (ExitPlanMode, AskUserQuestion, anything else). The next prompt, tool result or stop runs `herdr-ask clear`, which removes the label. The label only shows while Herdr reports the agent blocked, so one left by a denied prompt stays hidden; other blocked agents still show `needs you`.

## Needs you

An agent needs you when it is blocked on a prompt, or at its prompt after a turn. Blocked ones come first, then the longest waiting. Today lists them, and so does the web page. The terminal labels `herdr.seen=<state>` and `herdr.snooze=<ms>` leave an agent out on both.

`cmd-j` on macOS, `ctrl-alt-j` on Linux, goes to the next agent that needs you, starting over at the end. `agent.next` and `agent.prev` follow that order first, then the sidebar's order.

## Notifications

The sidebar footer's "Notify me for" chooses between Everything and Coordinators and my sessions; a click switches. The choice is the `notify` row of the board's `settings` table (schema/0022), so every window and the hub follow it. No table, no row or an unknown value means Everything; a board that can't be read keeps the last choice.

With Coordinators and my sessions, only coordinators and sessions not started by a run sound, toast or push. A run's workers still show on the board and in their coordinator's open items. A session counts as a run's when its task's last move out of To do was a run's claim, or a live coordinator handles it; split panes and sub-agents count as their tab's session. Each window labels all of those terminals on its machine `herdr.run=1` every 10 s (never cleared), and the hub reads that label and `herdr.coordinated`, climbing from a sub-agent to its parents.

- Sounds: when the choice changes to Coordinators and my sessions, the window turns off Herdr's own `sounds.enabled` in `settings.json`, keeps the earlier value in the mod's localStorage, and plays "blocked" and "done" itself for agents that qualify, only while Herdr's sounds stay off and were on before. Switching to Everything writes the earlier value back. It acts only on a change of choice (also kept in localStorage), so turning Herdr's sounds back on by hand holds across restarts. With the kept value lost, it counts as on.
- Toasts: the layout's `"toast": "projects"` makes this mod draw every notification, Herdr's own included. An agent's toast (`agent.focus`) for a session that doesn't qualify closes before it shows. An agent the window can't place still notifies.
- Login limits: a window toasts when a machine's Claude login ends within 3 days; see Phone alerts.
- Phone pushes: see Phone alerts.

## Overview

Overview sits beside Sessions, Today and Board in the top bar (`cmd-u` on macOS, `ctrl-alt-u` on Linux) and takes the board's place.

It starts with Waiting for you: every task in Review you haven't accepted (`tasks.accepted_at` unset), across projects, the longest waiting first, with its project, title and the first line of its worker's last report. A click opens the card. **Accept** and **Send back** (a note box) answer as the hub page's do: with the project's coordinator live, a line asking it to run `hb accept`, or carrying the note, left as a `herdr.board.web.<epoch ns>` label for its watch to send (straight to its terminal with `hc send` and the `[board]` prefix when its `herdr.watch.at` stamp is over 2 minutes old). Without one, Accept sets `accepted_at` and tells the task's agent to merge and push, and Send back clears `accepted_at` and sends the note to the agent. The window's leader sends them (`answers.js`), so a closed dialog can't cancel one. The row then says where it went; a later `hb done` offers both again. `To accept: N` in the sidebar's head opens the Overview scrolled to this list.

Then come the projects, one row each: those whose coordinator needs you first (as in Needs you), then by latest activity (a working agent, else the newest task change, report or agent status). A row shows:

- the coordinator's ringed logo and orange name, its state (needs you, working, idle, no coordinator), its question when it needs you (the blocked prompt, or its `hb ask`) and its last `hb note`;
- the project's agents working, blocked and idle, the coordinator and shells left out;
- its tasks in Review, In progress and To do;
- its active goals, each with its open tasks and those done in the last 30 days.

A click opens the coordinator, or the project's board when it has none. The pure logic is `mods/projects/overview.js`, tested in `tests/projects/overview.test.js`. The hub page's Projects tab shows the same rows (`hub/src/herdr_hub/overview_rows.py`).

## Today

Today sits beside Sessions, Overview and Board in the top bar (`cmd-y` on macOS, `ctrl-alt-y` on Linux) and takes the board's place. It reads across every project:

- Today's 3: up to three tasks you pick for the day, from Pick or a row's Pick for today. Picks are rows in `today_picks` (schema/0016) keyed by the machine's local date, so every machine shows the same three.
- Needs you: the same agents as the sidebar's list. A click opens the agent.
- Review: every task waiting for your review, oldest first.
- Urgent and high: open tasks of that importance that aren't in Review.
- Since you left: the task changes in `task_events` since the start of your last absence, one row per task. An absence is 30 minutes or more with the window in the background or closed; before the first one it counts from midnight.
- Untouched: projects with no task change for 3, 7 or 14 days (click the label to switch) and no agent working.
- Digest: the hub's last end-of-day digest, with Recap for what each agent reported that day.

The view reads the changes, the quiet projects and the digest when it opens and after each pull while it shows.

## Moving a session

Move to <machine> in a session's menu, or `scripts/handoff <terminal> <machine>`, moves a running agent to another machine. It waits for the agent's turn to end, then:

- Claude Code moves with its conversation. It is stopped with `/exit`, its transcript (`~/.claude/projects/<folder>/<id>.jsonl` and the folder beside it) is copied into the target's project folder with the worktree's path rewritten, and it starts there with `claude --resume <id>` and the same flags. Its first message says where it moved and that the old home's paths are now under the new one. The source's transcript is renamed to `<id>.jsonl.moved-to-<machine>` so it can't be resumed there too. Rewind history stays behind.
- Any other agent, or Claude Code with `--summary`, is asked for a handoff summary with `hb note`, and a fresh agent of the same program starts on the target with the task's first message and that summary. This needs a task.

The worktree's work, untracked files included, is committed to `handoff/<name>` without touching the source's branch or index, carried over in a git bundle and checked out on the target as the same branch at the same commit, with the changes uncommitted again. A target folder that already exists is never written over. Ignored files don't come along: the source worktree is removed afterwards only when it holds nothing ignored beyond what a build or install makes again (`node_modules`, `.venv`, `dist` and the like); otherwise it stays and the log says why. `--keep-source` always keeps it. A session in a main checkout moves only when that checkout is clean, into the target's checkout as it is.

The new tab opens in the repo's space on the target, the card (or the task's row for that repo) points at it, and the old tab closes. The card reads `Moved to <machine> …`, or `Move to <machine> failed: …`. When something fails before the new session starts, the target's copies are removed and the conversation resumes on the source in a new tab. Both open in front, unless `--background` (for a move you didn't start) opens them behind what the window shows. The log is `~/.cache/herdr-coven/handoff.log`.

## Cleanup

`scripts/cleanup` lists agent worktrees on every machine (`~/git/**/.claude/worktrees/*`, `~/.herdr/worktrees/*/*`) and Neon branches with size, age and a verdict. It is a dry run; `--apply` asks which of the numbered items to remove. Needs `uv`, `gh` and `neonctl` on the machine that runs it.

- A worktree is safe when it is clean, no process sits inside it, any session lock is stale, and its HEAD is in `origin/<default>` or in a merged PR's head (squash merges). Its local branch goes with it.
- A Neon branch is safe when its name matches a merged PR branch, a closed PR branch that no longer exists, or a done task's title (with or without the `worktree-` prefix). Default, long-lived and parent branches are kept.
- A worktree or Neon branch named after a task that isn't Done (its branch or its title) is kept.

Everything kept for another reason is marked `review`: dirty or unmerged worktrees, Neon branches no task or PR explains. Worktrees in use and protected Neon branches are just `keep`.

Each night at 03:30 (hub time) the hub runs `scripts/nightly-cleanup` on the first machine in `hub.toml` that answers. It runs `scripts/cleanup --auto`, which removes every safe item without asking and writes a row to `cleanup_runs`: what it removed, what is left to review and the branch count of each Neon project. A machine or Neon it couldn't reach keeps the items the last run found there. `--auto` stops before removing anything when it can't read the board's tasks.

The sidebar footer shows the last run, e.g. `Cleanup: 3 to review · 4.2 GB · Neon 9/10 on acme-site`: the items to review, the disk their worktrees take, and the Neon project with the most branches (orange at 9, red past the 10 included in the plan). It turns orange when no run has landed for 36 hours. A click lists the items with why each was kept.

When a task reaches Done, the window of its machine closes the task's session once the agent in its tab has sat idle for 15 seconds, timed as the coordinator's waits are (`status-times.js`), so a window that just started waits the full 15 seconds. It ends every helper the agent started (`hc run` terminals whose parent leads back to the tab), working or not, and closes the tab, whether or not the worktree stays: a background subagent or dev server left behind doesn't keep it open. A session that is working, blocked, or in front of you in the active window is left open, and a session no task is linked to is never closed. The close runs every 10 seconds on its own (`close-rules.js` holds the rule), apart from the cleanup pass below, so a cleanup call that never returns can't hold sessions open; a cleanup pass still running after 10 minutes no longer blocks the next one, and the window says `Cleanup pass stalled`. The card says `Session closed` and keeps the agent's last report; Herdr's recent list keeps the space.

Once the session has closed, `scripts/stop-worktree` stops what the task left running, for its worktree and each of its other repos' (`task_repos`): every process of yours whose working folder is inside the worktree (SIGTERM, then SIGKILL after 5 seconds) and the Docker containers named `<worktree name>-*`. Workers name their containers that way. Containers of an open task's worktree whose name extends this one stay, and when an open task's worktree has the same name, none are removed. A task's repos share a worktree name, so the stop waits until all its sessions on the machine have closed. Nothing outside the worktree is touched, so the coordinator and your own sessions elsewhere are safe; while any pane's folder is inside the worktree, it waits. Until Done, a task in Review keeps its dev servers as the preview. Each worktree is stopped once each time its task reaches Done (again after a window restart) and when its task is deleted (on the worktree's machine, by the deleting window, unless another open task works in the same folder), and what was stopped goes to `~/.cache/herdr-coven/task-cleanup.log`.

The worktree waits for the merge and uses `scripts/task-cleanup` with the same rules. Once the task's branch is on main, its session is closed and its processes are stopped, the window removes the worktree (never with `--force`) and the branch, and deletes Neon branches named after the git branch. The card says `Worktree removed, <size> freed`, or why it was kept: a branch not yet on main, uncommitted files, a process still inside. Kept worktrees stay on `scripts/cleanup`'s list with the same reason. Only tasks started with a recorded branch are cleaned; the run's log is `~/.cache/herdr-coven/task-cleanup.log`. The script runs from `~/git/herdr-coven`, so it needs `uv`, and `gh` and `neonctl` for squash merges and Neon.

## Hub service

`hub/` is `herdr-hub`, a Python service in Docker on the hub, in the Compose project `herdr-hub`. It follows `hc events` on every machine in `hub.toml` over ssh (`ssh <machine> ~/.local/bin/hc …`) and keeps every terminal's latest state in memory, saved to `data/agents.json` each minute. A stream that goes quiet past two heartbeats or drops is reopened, and the fresh snapshot replaces what that machine had. Each machine's own terminals come from its own stream; the copies of other machines' terminals that `hc events` relays are skipped.

Jobs that belong to no machine run here, each on its own schedule (`every` seconds or `daily_at` hub time) and never twice at once. Add one in `hub/src/herdr_hub/service.py`. `cleanup` is the nightly cleanup above; `cleanup_at` and `cleanup_command` in `hub.toml` override its time and command, and `POST /jobs/cleanup/run` runs it now. `board-backup` is described under Board database. `login-expiry` is described under Phone alerts.

The API listens on `127.0.0.1:8095` on the hub:

- `GET /health`, `GET /machines`: stream state and hc version per machine.
- `GET /agents`, `GET /terminals` (`?machine=`): terminals that report an agent status, or all of them.
- `GET /jobs`, `POST /jobs/<name>/run`.
- `GET /alerts`: pending and sent phone alerts, and coordinators whose window watch has stopped. `POST /alerts/test` sends a test push.

### Board database

`herdr-db` (Postgres 18) holds the board on the hub, on `127.0.0.1:5440`, in UTC. `herdr-sql` sits in front of it and answers Neon's HTTP `/sql` protocol, which every client speaks (one query, or `queries` run as one transaction), at `https://<hub host>:8097`. It's reachable on the tailnet only, through `tailscale serve`. A request's `Neon-Connection-String` header must carry the database password. `scripts/deploy-hub` brings both up and the first time creates `data/db.env` with the `herdr` and `replicator` passwords.

The `standby` machine in the board config can keep a standby. `herdr-db-standby` streams every change from the hub (a replication slot named after that machine, through `tailscale serve --tcp=5440` on the hub). Its own `herdr-sql` answers at `https://<standby host>:8097` and refuses writes while it is a standby. `scripts/deploy-standby`, run on that machine, sets both up in `standby.dir` from `origin/main`; its first run copies the hub's database with `pg_basebackup`. While that machine is off, the hub keeps up to 2 GB of changes for it. Past that, stop `herdr-db-standby`, delete `<standby.dir>/standby/data/postgres` (owned by the container's postgres user, so `sudo rm -rf`) and run `scripts/deploy-standby` again. Keep the standby's live files out of file backups; the dumps below are the backup.

`board-backup` runs at 03:00 hub time (`backup_at` in `hub.toml`). It runs `pg_dump` into `data/backups` on the hub, keeps two weeks there, and copies the latest to `board.dump` in each machine's `backup_dir` in `hub.toml` (`~/.local/share/herdr-board` unless set; point it at a folder you back up). It pushes to ntfy when the dump fails, a machine misses its copy, or no standby is streaming while the board config has a `standby` block. Restore a dump with `pg_restore --no-owner -d <database> board.dump`.

When the hub is down, `scripts/board-failover` on the standby's machine promotes the standby and points every machine at `<standby host>:8097`. It refuses while the hub's board still answers; `--force` overrides. Windows read the new address after their next failed request. To move back once the hub is up:

1. On the standby's machine: `tailscale serve --bg --tcp=5440 tcp://127.0.0.1:5440`.
2. On the hub: stop `herdr-db`, move `~/<hub.dir>/data/postgres` aside, and fill it with `pg_basebackup -h <standby host> -p 5440 -U replicator -R -X stream` (in a `postgres:18` container, as `scripts/deploy-standby` does). Start `herdr-db`.
3. Stop the standby machine's `herdr-sql`, promote the hub (`docker exec herdr-db psql -U herdr -d herdr -c 'select pg_promote()'`) and point every machine back with `python3 scripts/board_config.py ~/.config/herdr-board/config.json <hub host>:8097`.
4. On the standby's machine: `tailscale serve --tcp=5440 off`, stop `herdr-db-standby`, delete `<standby.dir>/standby/data/postgres`, run `scripts/deploy-standby`.

### Digest

At 19:00 hub time the `digest` job reads the day's `task_events` and the board and writes a row to `digests` (schema/0016): today's picks and how they ended, what moved to Done, what waits for your review, agents asking, and what is still in progress. With `recaps` on it adds each task agent's reports of the day. The Today view shows the latest one, and a push goes to ntfy unless nothing changed all day. `[digest]` in `hub.toml` sets the time and the recaps; `POST /jobs/digest/run` writes today's now.

### Phone alerts

The service pushes to `herdr-ntfy`, a self-hosted ntfy container beside it, when an agent has been blocked for 2 minutes, or 5 seconds after it finishes (working to done or idle) if it hasn't gone back to work. It pushes only while you are away: no Herdr window is in front, or the one in front has had no input for 2 minutes. Before each push it runs `herdr-presence` on every machine over ssh; the mod writes the window's state to `~/.cache/herdr-coven/window.json` every 30 s, so an older file counts as a closed window. Each push opens that agent's page on the tailnet web page. Topic, delays and links are in `hub.toml` under `[alerts]`. With "Notify me for" on Coordinators and my sessions (see Notifications), a session labelled `herdr.run` or `herdr.coordinated` (or a sub-agent under one) doesn't push unless it is a coordinator; the hub reads the setting at most every 15 s, and a board it can't read means Everything. `GET /alerts` counts those as `muted_runs`.

It also watches the window's watch, at the desk or away. Each watch pass labels the coordinator's terminal `herdr.watch.at=<epoch ms>`. When a live coordinator's stamp hasn't changed for 2 minutes (`watch_stale_seconds`, timed by the hub's clock, so the window's clock doesn't matter), or it has none 2 minutes after the coordinator appeared, restarted or its machine's stream reconnected, the hub pushes `Herdr watch stopped on <machine> (<project> coordinator)` once. A fresh stamp ends the incident, and a later stop pushes again. While the machine's stream is down nothing is pushed: that's a machine problem, not a watch problem.

And it watches each machine's Claude login, at the desk or away. Agents use the claude.ai login, which has a time limit and can't be renewed past it; `claude auth status` keeps `loggedIn` true after the limit, so the `login-expiry` job reads `loginExpiresAt`. It runs when the service starts and every hour after, and reads a machine once a day once it answers, over ssh through `hc exec` (a plain ssh shell on macOS can't read the login from the Keychain and says logged out); a machine that doesn't answer is skipped without a push and tried the next hour. When a login ends within 3 days, or has ended, it pushes `Claude login on <machine> ends <date>` (or `ended`) with `Run claude auth login on <machine>.`, once a day per machine (hub local date, kept in `data/login-alerts.json` across restarts). Each window does the same check for every machine, a minute after it starts and then daily, and shows the same alert as a toast, once a day per machine (`login-alerts.js`, the dates in the mod's localStorage). The logic is in `hub/src/herdr_hub/login_expiry.py` and `mods/projects/login-expiry.js`, both tested.

To get them, install the ntfy app on the phone (on the tailnet), add the server `https://<hub host>:2586` and subscribe to `herdr`. ntfy is reachable only on the tailnet, through `tailscale serve`, so anyone on the tailnet can subscribe.

`scripts/deploy-hub` copies `origin/main`'s `hub/` and the deploying machine's `~/.config/herdr-board/hub.toml` (the service's settings; `hub/config.example.toml` shows them) to `~/<hub.dir>` on the hub (`hub.ssh`, `hub.host` and `hub.dir` in the board config), writes its `VERSION` and `.env` (time zone, host, user ids) and runs `docker compose -p herdr-hub up -d --build` there. `--board-only` starts just the board, `--set-board` points this machine's config at it, and `--move-from <folder>` moves an existing hub's folder to `hub.dir` once (docs/hub.md). Run the tests with `cd hub && uv run pytest`.

### Web page

`https://<hub host>:8096` is the control plane away from the desk, made for the phone and reachable only on the tailnet. It follows the sidebar's shape: each project, its coordinator on top, then each repo with the agents working in it. Two tabs along the bottom:

- **Needs you** (`/`): agents waiting on you or asking, under their projects, draft specs from projects whose coordinator runs, with Approve and Comment, and finished work in Review, with Accept and Send back. With the project's coordinator live, these answers go to it as `[board]` messages (Accept asks it to run `hb accept`): the hub labels the coordinator's terminal `herdr.board.web.<epoch ns>=<line>`, and its window's watch sends the line with its other messages and takes the label off, so it waits out a draft like they do. A coordinator whose `herdr.watch.at` stamp is over `watch_stale_seconds` old gets the line straight away with `hc send`; without one, Accept tells the task's agent to merge and push, and its next `hb done` moves the card to Done, and Send back goes to the task's agent.
- **Projects** (`/projects`): the window's Overview rows (see Overview; `/api/overview` returns them as `rows`), then agents outside every project. A row opens its coordinator's conversation, or the project's page when it has none. A project logo comes from `GET /api/projects/<id>/icon` (`project_icons`). A project's page (`/projects/<id>`): its coordinator and its last note, finished work, specs (read from `~/git/hq/<project>/specs` on the coordinator's machine, `hub/src/herdr_hub/hq_notes.py`), active goals with their open tasks, its sessions by repo, and a form to add a task. An agent sits in a project and repo by its task (`herdr.tab`), its coordinator label, the project it was dragged into (`herdr.project`), or the repo folder it works in.

Any agent opens as a conversation (`/agents/<machine>/<address>`): for Claude Code, its transcript (`herdr.claude-session` names it; `hub/src/herdr_hub/transcript.py`) rendered as chat with tool calls folded, refreshed while it works; for anything else, or with Screen, the last lines of its screen. The composer sends with `hc send` (Send anyway when it's blocked), the prompt keys show while it's blocked (`hc keys`: 1–4, arrows, Tab, Shift+Tab, Enter, Esc, Ctrl+C), and a permission request shows its Allow and Deny (see Approvals). The page polls `/api/overview` every 4 s while it's visible.

The page has its own listener on `127.0.0.1:8096`, published with `tailscale serve` (never funnel), so only tailnet devices reach it. It answers only the Tailscale logins in `web_logins` in `hub.toml`, read from the `Tailscale-User-Login` header serve adds; anyone else gets 403. Writes must be JSON from the page's own origin. `scripts/deploy-hub` sets up the serve entry and copies the deploying machine's `~/.config/herdr-board/config.json` to `data/board.json` on the hub for the board.

### Approvals

When Claude Code asks for permission in a Herdr terminal, `herdr-approve` posts the request to the web page (`POST /api/approvals`, through the same `tailscale serve` address and login check) and waits up to 900 s for an answer. Claude Code shows its own prompt the whole time and takes whichever answer comes first. The agent's card on the page shows the tool, what it runs or touches, and Allow, Always allow (the rule the prompt would save, when it offers one) and Deny with an optional reason. It asks only when the board config's `hub` block has `host` and `"web": true`. With no answer in time, or no hub, the hook prints nothing and the prompt stays.

Answering in the terminal withdraws the request: the hub drops it once the agent leaves blocked, and the hook withdraws it when Claude Code ends it. Questions and plan approvals are left to the card's keys. The hook's errors go to `~/.cache/herdr-coven/approve.log`; `HERDR_HUB_URL` and `HERDR_MACHINE` override the address and the machine name.

## Config

Everything machine-specific lives outside the repo, so the repo can be published as is (see Publishing). `~/.config/herdr-board/config.json` is the same file on every machine (`examples/` has both halves):

- `machines`: each hostname to the machine's name; `labels`: how rows and cards show each machine.
- `hosts.<machine>`: its `ssh` target, `platform` (`linux` or `macos`) and `slots` (tasks a run may start there at once, 2 unless set). `scripts/deploy`, cleanup, handoff and `hb start` read it.
- `board`: `host` and `url` of the board's database (see Board database).
- `hub`: the machine that holds the hub role (`machine`, `ssh`, `host`, `dir`, and `web` once the web page runs; see Hub service). Any always-on Linux box with Docker can hold it.
- `standby`: the machine with the board's standby (`machine`, `host`, `dir`), optional.
- `person`: the person's name in the coordinators' shift notes (`You` unless set); `hq`: the coordinators' notes repo under the home folder (`git/hq` unless set).
- `publish.dir`: where `scripts/publish-coven` builds coven (`~/.cache/herdr-coven/public` unless set).

`bin/herdr_config.py` reads it for Python and shell (`herdr_config.py self|machines|ssh <m>|platform <m>|get <key> [default]`); the mod reads it in `db.js` and `machines.js`. A hostname matches exactly, then by its first label with case ignored. `~/.config/herdr-board/hub.toml` holds the hub service's settings (`hub/config.example.toml`), needed on each machine that runs `scripts/deploy-hub`. `scripts/doctor` checks all of it and says how to fix what's missing.

## Deploy

`scripts/deploy` from any machine copies this checkout's `main` to every machine in the config's `hosts` over SSH and runs `herdr-app check` on the mod on each. It only deploys a clean `main` that matches `origin/main`. Each machine that passes gets `mods/projects/VERSION` (sha, time, deploying machine), and the deploy is recorded in the `deployments` table. A machine that can't be reached is skipped, and so is one without a clone at `~/git/herdr-coven`, since the mod runs scripts from there.

When a window starts or comes forward, it compares its `VERSION` with the newest deployment. If it is behind, it pulls `~/git/herdr-coven` (`git pull --ff-only`, which must be on `main`) and runs `scripts/deploy --local`. The sidebar footer shows the running commit, `Updated to <sha>` after a catch-up, or `Behind: running <old>, latest <new>` in red when the catch-up fails. The catch-up log is at `~/.cache/herdr-coven/catch-up.log`.

The board's address and credentials live outside the repo in `~/.config/herdr-board/config.json` (`board.host`, `board.url`). The database passwords are in `~/<hub.dir>/data/db.env` on the hub.

## Publishing coven

This repo is published as herdr-coven on GitHub, from this repo itself. On request, `scripts/publish-coven` (from the main checkout, on a `main` that matches `origin/main`) copies the tracked files, minus the paths `.publish-private` lists, into the clone of the public repo at `publish.dir`. It scans every file for personal data and fails with `file:line` on any hit: names and hostnames of the machines, ssh users and hosts, the hub, standby and board hosts and the tailnet's name, Tailscale addresses, emails other than example ones, home folders, the person's name, every project and repo name on the board, `hub.toml`'s logins and folders, and secrets (tokens, private keys, connection strings with a password). Words that are ordinary or this project's own are allowed in `scripts/publish_lib/allowed.txt`. It then runs the tests in the copy (hub, guard, `hb`, mod logic, `bash -n`, `herdr-app check`, `scripts/schema-snapshot --check`) and commits `Publish herdr-coven <sha>` with the subjects of the commits since the last publish (leaving out any the scan would refuse, and scanning the message itself) and a `Published-from` trailer. A failure leaves the clone as it was. It never pushes: the commit is reviewed, then pushed by hand.

`RECIPE.md` and `preview.png` at the root are coven's entry in the Herdr gallery (herdr.dev/layouts), which lists public repos with the `herdr-layout` topic. `preview.png` is the top 1600x900 of `docs/images/overview.png`; crop it again when that screenshot changes.

## Renaming a clone

`scripts/move-checkout <old> <new> [--board]` renames a repo's clone on the machine it runs on: it moves `~/git/<old>` to `~/git/<new>` and leaves a symlink at the old path (live sessions and an older deployed mod keep working), repairs the clone's worktrees, moves `~/.cache/<old>` and Claude Code's transcripts for the clone and its worktrees the same way, and with `--board` renames the repo on the board (`subprojects.repo` and `name`; its id stays). The same command with the names swapped undoes it. Remove the symlinks once nothing uses the old path.

## When something is off

- **A run doesn't start anything:** the window of the run's machine must be open on `projects-dracula`; runs start from that window. On a Linux machine it can be opened remotely: `ssh <machine> 'DISPLAY=:0 XAUTHORITY=$HOME/.Xauthority setsid nohup ~/.local/bin/herdr-app >/tmp/herdr-app.log 2>&1 </dev/null &'`, then `herdr-app do layout.switch --name projects-dracula` there. A card's line says why a task waits (slots, an unmerged dependency, folder trust).
- **An agent is stuck:** Needs you shows what it waits on; reply from the sidebar, the board card, or the hub page. Text greyed out in an agent's input box is Claude Code's suggested next prompt, not something typed.
- **A machine runs old code:** the sidebar footer shows the running commit; a window behind the latest deploy catches up when it comes forward (`~/.cache/herdr-coven/catch-up.log`).
- **The window breaks after a deploy:** `ctrl-alt-shift-escape` switches to Herdr's default layout; fix on a branch, merge, deploy again. Run `herdr-app check <worktree>/mods/projects` before merging, and avoid circular imports between mod files (they crashed the window once).
- **The hub is down:** the board is down with it. If it won't come back soon, run `scripts/board-failover` on the standby's machine (see Board database).
- **Logs:** `~/.cache/herdr-coven/` (task-cleanup, handoff, approve, catch-up).
