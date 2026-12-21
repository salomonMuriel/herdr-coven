# The hub

The hub is the always-on part: a job, not a kind of machine. Any Linux box with Docker on
your tailnet can hold it (a Raspberry Pi, a NAS, a home server, a small VPS); the `hub` block
in the config says which. Optional, after [INSTALL.md](../INSTALL.md). In the recommended
setup the same box holds the board ([docs/database.md](database.md), option 1). It adds:

- phone alerts through a self-hosted [ntfy](https://ntfy.sh) when an agent is blocked or
  finishes while you're away, and when a Claude login is about to end,
- a web page on the tailnet to read and answer agents from a phone, accept finished work,
  approve specs and answer Claude Code's permission prompts,
- the nightly cleanup (replacing the cron line from INSTALL.md step 11), a nightly backup of
  the board when it lives on the box, and an end-of-day digest in the Today view,
- optionally, a standby copy of the board on one of your machines.

docs/reference.md, "Hub service", describes each part.

## Requirements

- The box set up as in [docs/database.md](database.md), option 1 (Docker usable without
  sudo, Tailscale with Tailscale SSH, MagicDNS and HTTPS certificates), and the `hub` block
  in the config (see `examples/config.hub.example.json`) with `"web": true`, which tells
  `herdr-approve` the web page exists.
- Every machine accepts SSH from the box without a password, since the service follows
  `hc events` on each one. Tailscale SSH does this on Linux. On macOS, turn on Remote Login
  and add the key `scripts/deploy-hub` prints at the end to `~/.ssh/authorized_keys`.

## Set up

1. On each machine you deploy from:

   ```sh
   cp ~/git/herdr-coven/hub/config.example.toml ~/.config/herdr-board/hub.toml
   ```

   Set `web_logins` to the person's Tailscale login and list every machine with the same
   names as the config and how the box reaches it.

2. Deploy the whole service (the board's containers stay as they are):

   ```sh
   cd ~/git/herdr-coven && scripts/deploy-hub
   ```

   It runs the Docker Compose project `herdr-hub` in `~/<hub.dir>` on the box: `herdr-hub`,
   `herdr-ntfy` and the board's `herdr-db` and `herdr-sql`. It publishes the web page
   (`:8096`) and ntfy (`:2586`) on the tailnet only with `tailscale serve`, and prints the
   web page's address.

3. **(person)** Phone alerts: install the ntfy app, add the server `https://<hub host>:2586`
   and subscribe to `herdr`. `curl -X POST http://127.0.0.1:8095/alerts/test` on the box
   sends a test.

4. Remove the nightly cleanup cron line if you added one; the hub runs it now.

## Moving the hub's folder

`scripts/deploy-hub --move-from <old folder>` (relative to the box's home) moves an existing
hub to `hub.dir` once: it builds the new image first, stops the hub's containers, moves the
folder with its data and passwords, and starts them again from there. The board is down for
the restart. It prints how to go back.

## A standby (optional)

With the board on the box, one of your Linux machines with Docker can keep a streaming copy
(Docker Desktop on macOS can't run it). Add the `standby` block from
`examples/config.hub.example.json` (`machine` is its name in the config, `host` its MagicDNS
name, `dir` where its data lives) and run `scripts/deploy-standby` on that machine. When the
box dies, `scripts/board-failover` there promotes the copy and points every machine at it.
docs/reference.md, "Board database", has the way back.
