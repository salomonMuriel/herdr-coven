// Once a Done task's sessions have closed, scripts/stop-worktree stops what it left running in its
// worktrees (processes working inside them, `<worktree name>-*` containers). In Review they keep
// running as the preview. Each part is stopped once each time the task reaches Done, and when the
// task is deleted (delete-task.js).
import { exec, panes, notify } from "herdr";
import { data } from "./store.js";
import { self, machineInfo, execTarget } from "./machines.js";
import { taskPlace } from "./worktrees.js";
import { liveSession } from "./close-sessions.js";
import { partsOf, partKey } from "./task-repos.js";

const TIMEOUT_MS = 60000;

const scriptPath = (home) => `${home}/git/herdr-coven/scripts/stop-worktree`;
const logPath = (home) => `${home}/.cache/herdr-coven/task-cleanup.log`;

const RUN = 'log="$1"; shift; mkdir -p "$(dirname "$log")"; echo "== $(date) stop $3" >> "$log"; "$@" >> "$log" 2>&1';

const stopped = new Set();

const stopKey = (part) => `${partKey(part)}@${part.done_at ?? 0}`;

export const wasStopped = (part) => stopped.has(stopKey(part));

const inside = (cwd, root) => cwd === root || cwd.startsWith(`${root}/`);

// A pane still working in the worktree (the person, say) keeps it running until it leaves.
const inUse = (path) => panes().some((p) => p.cwd && inside(p.cwd, path));

// The task's parts share a worktree name, so their containers do too: wait for all its sessions here.
function taskStillOpen(part, machine) {
  const task = data().tasks.find((t) => t.id === (part.partOf ?? part.id));
  return Boolean(task) && partsOf(task).some((p) => p.machine === machine && liveSession(p));
}

const worktreeName = (part) => part.branch.replace(/^worktree-/, "");

// Worktree names of open tasks on the machine, whose containers must stay.
function openWorktreeNames(machine, exceptTaskId = null) {
  return data().tasks.filter((t) => t.status !== "done" && t.id !== exceptTaskId).flatMap(partsOf)
    .filter((p) => p.machine === machine && p.branch).map(worktreeName);
}

// What the script did, or why it refused, is in the log on the part's machine.
async function stop(part, path, spare) {
  const home = machineInfo().homes?.[part.machine];
  if (!home) return;
  const args = [scriptPath(home), "--path", path, ...spare.flatMap((name) => ["--spare", name])];
  try {
    await exec("sh", ["-c", RUN, "sh", logPath(home), ...args], { timeout: TIMEOUT_MS, on: execTarget(part.machine) });
  } catch (error) {
    notify({ title: `Couldn't stop what ${part.title} left running`, body: String(error.message ?? error), level: "error" });
  }
}

// The Done parts still holding a worktree on this machine, as cleanup.js picks them.
export async function stopFinishedWorktrees(parts) {
  const machine = self();
  const pending = parts.filter((part) => !wasStopped(part) && !taskStillOpen(part, machine));
  if (!pending.length) return;
  const spare = openWorktreeNames(machine);
  for (const part of pending) {
    const place = taskPlace(part);
    if (!place || inUse(place.path)) continue;
    stopped.add(stopKey(part));
    await stop(part, place.path, spare);
  }
}

// Worktree folders other open tasks work in on the machine (two tasks from one issue share one).
function openWorktreePaths(machine, exceptTaskId) {
  return new Set(data().tasks.filter((t) => t.status !== "done" && t.id !== exceptTaskId).flatMap(partsOf)
    .filter((p) => p.machine === machine && p.branch).map((p) => taskPlace(p)?.path).filter(Boolean));
}

// A deleted task's parts, on whichever machine each worked: once the row is gone nothing else would.
export async function stopDeletedWorktrees(parts) {
  for (const part of parts.filter((p) => p.machine && p.branch)) {
    const taskId = part.partOf ?? part.id;
    const place = taskPlace(part);
    if (!place || inUse(place.path) || openWorktreePaths(part.machine, taskId).has(place.path)) continue;
    await stop(part, place.path, openWorktreeNames(part.machine, taskId));
  }
}
