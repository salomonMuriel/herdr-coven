# herdr-coven

herdr-coven adds projects, task boards and coordinators to [Herdr](https://herdr.dev), the app
that runs coding agents in terminals. You use it to give agents work across several repos and
machines, and to see which ones need you.

- **Projects:** the sidebar groups your repos into projects and lists the agent sessions in each,
  on every machine.
- **Boards:** each project has a board of tasks. A task can wait on others, and one click runs a
  whole chain of them.
- **Coordinators:** an agent that plans a project with you, splits the work into tasks, runs other
  agents on them and checks what they did. It doesn't write code.
- **Unattended agents:** each one works in its own worktree and doesn't stop to ask about small
  things. With Claude Code, a guard refuses production deploys, force pushes and other risky
  actions.
- **Accept or Send back:** finished work waits for you. Accept has the agent merge it; Send back
  returns it with your note.
- **Overview:** what waits for you across every project, and how each project is going.
- **Phone:** alerts when an agent is stuck or finishes while you're away, and a private web page to
  answer agents and accept work.
- **Hub:** an optional always-on computer of yours that sends the alerts, serves the web page and
  cleans up finished work at night.

![A project's board, with its sessions and orange coordinator in the sidebar](docs/images/board.png)

![The Overview: finished work to accept or send back, then a row per project](docs/images/overview.png)

![An agent blocked on a permission prompt, marked in the sidebar](docs/images/sessions.png)

![Today, a view of the day across every project](docs/images/today.png)

<img src="docs/images/phone.png" alt="Answering agents and accepting work from a phone" width="320">

## Install

Follow [INSTALL.md](INSTALL.md), or give it to a coding agent. You need Herdr already installed.

How everything works in detail is in [docs/reference.md](docs/reference.md). Released into the
public domain ([LICENSE](LICENSE)).
