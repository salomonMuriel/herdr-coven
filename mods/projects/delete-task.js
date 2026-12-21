// Deleting a task closes its sessions first and deletes the row once they are gone. While the row
// exists every window still links those sessions to it, so none of them becomes a work item, on
// either machine or after a restart. Then scripts/stop-worktree stops what the task left running.
import { shared, setShared, spaces, notify } from "herdr";
import { data, removeRow, pull } from "./store.js";
import { canonical, self } from "./machines.js";
import { liveSession, closeSessionNow } from "./close-sessions.js";
import { reachable, queueClose, queuedClose } from "./pending-closes.js";
import { partsOf } from "./task-repos.js";
import { stopDeletedWorktrees } from "./stop-worktrees.js";

const KEY = "projects.pendingDeletes";
const RECLOSE_MS = 15000;
// A machine that has just answered may not have listed its tabs yet.
const SETTLE_MS = 6000;
const BUSY = new Set(["working", "blocked"]);

const pendingDeletes = () => shared(KEY) ?? [];
const reachableSince = new Map();

export const isDeleting = (taskId) => pendingDeletes().some((entry) => entry.taskId === taskId);

export const isBusy = (session) => BUSY.has(session.agent);

// A tab already queued to close on an offline machine is hidden from sessions() but still open.
function sessionOf(part) {
  const live = liveSession(part);
  if (live) return { id: live.id, tabId: live.tabId, machine: live.machine, agent: live.agentStatus ?? null };
  const queued = part.tab ? queuedClose(part.tab) : null;
  return queued ? { id: part.tab, tabId: queued.tabId, machine: queued.machine, agent: null } : null;
}

// Each open session of the task, in its own repo and its other repos.
export function openSessions(task) {
  const repos = new Map(data().subprojects.map((sp) => [sp.id, sp.name]));
  return partsOf(task).map((part) => [part, sessionOf(part)]).filter(([, session]) => session)
    .map(([part, session]) => ({ ...session, repo: repos.get(part.subproject_id) ?? "no repo" }));
}

function closeOne(session) {
  if (!reachable(session.machine)) return queueClose(session);
  try {
    closeSessionNow(session);
  } catch (error) {
    notify({ title: `Couldn't close the session in ${session.repo}`, body: String(error.message ?? error), level: "error" });
  }
}

export function closeTaskSessions(task) {
  const sessions = openSessions(task);
  for (const session of sessions) closeOne(session);
  return sessions;
}

// The row goes now when nothing is open; the stop step still runs from the sidebar, since a
// closed dialog's requests are cancelled.
export function deleteTask(task, actor = "person") {
  if (isDeleting(task.id)) return;
  const sessions = closeTaskSessions(task);
  const deleted = sessions.length === 0;
  if (deleted) removeRow("tasks", task.id, actor);
  setShared(KEY, [...pendingDeletes(), { taskId: task.id, actor, sessions, parts: partsOf(task), deleted, closedAt: Date.now() }]);
}

async function findTask(id) {
  const known = data().tasks.find((t) => t.id === id);
  if (known) return known;
  await pull();
  return data().tasks.find((t) => t.id === id) ?? null;
}

// From the coordinator's hb: `herdr-app do projects.coordinator-<verb>[-yes]-<id>`. Without yes a
// delete leaves a task with open sessions alone. A task the window doesn't load (Done over 30
// days ago) has no session it could link, so its row goes as is.
export async function runTaskCommand(command, actor) {
  const words = command.split("-");
  const [verb, id, confirmed] = [words[0], words.at(-1), words.includes("yes")];
  const task = await findTask(id);
  if (verb === "delete" && !task) return removeRow("tasks", id, actor);
  if (!task) return;
  if (verb === "close") return closeTaskSessions(task);
  if (verb !== "delete") return;
  if (!confirmed && openSessions(task).length > 0) {
    notify({ title: `${task.title} wasn't deleted`, body: "It has open sessions; the coordinator needs your go-ahead (--yes)", level: "warning" });
    return;
  }
  deleteTask(task, actor);
}

function noteReachable(machines, now) {
  for (const machine of machines) {
    if (!reachable(machine)) reachableSince.delete(machine);
    else if (!reachableSince.has(machine)) reachableSince.set(machine, now);
  }
}

function tabsKnown(machine, now) {
  if (machine === self()) return true;
  return reachableSince.has(machine) && now - reachableSince.get(machine) >= SETTLE_MS;
}

const listedTabs = () => new Set(spaces().flatMap((space) => space.tabs.map((tab) => canonical(tab.id))));

const stillOpen = (session, listed, now) => !tabsKnown(session.machine, now) || listed.has(session.id);

// A session started for the task while it waits is closed as well.
function advance(entry, listed, now) {
  const task = entry.deleted ? null : data().tasks.find((t) => t.id === entry.taskId);
  if (!task) return { done: true, entry };
  const known = new Set(entry.sessions.map((s) => s.id));
  const fresh = openSessions(task).filter((s) => !known.has(s.id));
  for (const session of fresh) closeOne(session);
  const sessions = [...entry.sessions, ...fresh];
  const open = sessions.filter((s) => stillOpen(s, listed, now));
  if (open.length === 0) {
    removeRow("tasks", task.id, entry.actor);
    return { done: true, entry: { ...entry, parts: partsOf(task) } };
  }
  if (now - entry.closedAt < RECLOSE_MS) return { done: false, entry: { ...entry, sessions } };
  for (const session of open.filter((s) => !fresh.includes(s))) closeOne(session);
  return { done: false, entry: { ...entry, sessions, closedAt: now } };
}

let running = false;

// The sidebar's leader calls this every 2 s.
export async function runPendingDeletes() {
  if (running || pendingDeletes().length === 0) return;
  running = true;
  try {
    const now = Date.now();
    noteReachable(new Set(pendingDeletes().flatMap((entry) => entry.sessions.map((s) => s.machine))), now);
    const listed = listedTabs();
    const finished = [];
    const kept = [];
    for (const entry of pendingDeletes()) {
      const result = advance(entry, listed, now);
      (result.done ? finished : kept).push(result.entry);
    }
    setShared(KEY, kept);
    for (const entry of finished) await stopDeletedWorktrees(entry.parts);
  } finally {
    running = false;
  }
}
