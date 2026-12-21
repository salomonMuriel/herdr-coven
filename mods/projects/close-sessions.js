// Closes a Done task's session on this machine once its agent has been quiet for a while, and
// ends every helper it started (hc run terminals whose parent chain leads to the tab). The
// worktree is a separate step that waits for the merge. Sessions with no task are never touched.
import { panes, terminals, focused, window, run } from "herdr";
import { data } from "./store.js";
import { self } from "./machines.js";
import { sessions } from "./model.js";
import { timedTerminals } from "./attention.js";
import { partsOf, partKey } from "./task-repos.js";
import { terminalTree as treeOf, closable } from "./close-rules.js";

const RETRY_MS = 60000;

const closedAt = new Map();

export function liveSession(task, all = sessions()) {
  if (!task.tab) return null;
  return all.find((s) => s.id === task.tab && s.task?.id === task.id) ?? null;
}

function tabTerminals(session) {
  return panes().filter((p) => p.tab === session.tabId && p.terminal).map((p) => p.terminal);
}

function terminalTree(session, all) {
  return treeOf(tabTerminals(session), all);
}

// The person may be reading the agent's last reply.
const inView = (session) => Boolean(window()?.active) && focused()?.tab === session.tabId;

function canClose(session, tree, now) {
  return closable({ status: session.status, inView: inView(session), own: tabTerminals(session), tree, now });
}

function close(session, tree) {
  const own = new Set(tabTerminals(session));
  for (const helper of tree.filter((t) => !own.has(t.address) && t.state !== "finished")) {
    run("terminal.kill", { terminal: helper.address });
  }
  run("tab.close", { id: session.tabId, confirmed: true });
}

// Ends the session's helpers and closes its tab, agent and all, whatever they are doing.
export function closeSessionNow(session) {
  close(session, terminalTree(session, terminals()));
}

export function closeFinishedSessions() {
  const machine = self();
  if (!machine) return;
  const now = Date.now();
  const all = timedTerminals();
  let live = sessions();
  for (const task of data().tasks.filter((t) => t.status === "done").flatMap(partsOf)) {
    if (task.machine !== machine) continue;
    if (now - (closedAt.get(partKey(task)) ?? 0) < RETRY_MS) continue;
    const session = liveSession(task, live);
    if (!session || session.machine !== machine) continue;
    const tree = terminalTree(session, all);
    if (!canClose(session, tree, now)) continue;
    close(session, tree);
    live = live.filter((s) => s !== session);
    closedAt.set(partKey(task), now);
  }
}
