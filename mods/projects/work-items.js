// Work items: an agent session in a project that started without a task gets one (kind
// 'work') once the session has a title of its own, so the board shows all the work under way.
// Its title follows the session's, and it moves to Done when the
// session goes, or when the session is linked to another task (a link made by hand, or a run's
// task whose tab landed after the work item). Each window does this for its own machine's sessions.
import { data, write, newId } from "./store.js";
import { sessions } from "./model.js";
import { self } from "./machines.js";

// A tab can drop out of the list for a moment while herdr-core reconnects.
const GONE_AFTER_MS = 60000;
const TITLE_CHARS = 120;

const created = new Set();
const missingSince = new Map();

// A tab named after its program ("Claude Code") hasn't told what it works on yet.
const named = (s) => Boolean(s.ownTitle) && s.ownTitle !== s.program?.name && s.ownTitle !== "Terminal";

const untracked = (s, machine) =>
  s.machine === machine && s.projectId && !s.task && !s.coordinator && s.agentStatus && (s.turn ?? 0) >= 1 && named(s) && !created.has(s.id);

function titleOf(s) {
  const text = s.ownTitle.trim();
  return text.length > TITLE_CHARS ? `${text.slice(0, TITLE_CHARS - 1)}…` : text;
}

function renamedItems(machine, all) {
  const byTab = new Map(all.map((s) => [s.id, s]));
  return data().tasks.filter((t) => t.kind === "work" && t.status === "doing" && t.machine === machine && t.tab)
    .map((task) => [task, byTab.get(task.tab)])
    .filter(([task, s]) => s && s.task?.id === task.id && named(s) && titleOf(s) !== task.title);
}

const renameQuery = ([task, s]) => ["update tasks set title = $2, updated_at = now() where id = $1 and kind = 'work'", [task.id, titleOf(s)]];

function insertQuery(s) {
  return [`insert into tasks (id, project_id, subproject_id, kind, title, status, tab, machine, position)
    select $1, $2, $3, 'work', $4, 'doing', $5, $6, coalesce((select min(position) from tasks where project_id = $2 and status = 'doing'), 1) - 1
    where not exists (select 1 from tasks where tab = $5 and status <> 'done')`,
  [newId(), s.projectId, s.subprojectId, titleOf(s), s.id, s.machine]];
}

function supersededItems(machine) {
  const tasks = data().tasks;
  const heldByTask = new Set(tasks.filter((t) => t.kind !== "work" && t.status !== "done" && t.tab).map((t) => t.tab));
  return tasks.filter((t) => t.kind === "work" && t.status === "doing" && t.machine === machine && (!t.tab || heldByTask.has(t.tab)));
}

function closedItems(machine, live, now) {
  const gone = [];
  for (const task of data().tasks.filter((t) => t.kind === "work" && t.status === "doing" && t.machine === machine && t.tab)) {
    if (live.has(task.tab)) {
      missingSince.delete(task.tab);
      continue;
    }
    if (!missingSince.has(task.tab)) missingSince.set(task.tab, now);
    if (now - missingSince.get(task.tab) >= GONE_AFTER_MS) gone.push(task);
  }
  return gone;
}

const doneQuery = (task, report) => [`update tasks set status = 'done', done_at = now(), report = $2, report_kind = 'note',
    reported_at = now(), updated_at = now() where id = $1 and status = 'doing'`, [task.id, report]];

export async function trackWorkItems(now = Date.now()) {
  const machine = self();
  if (!machine) return;
  const all = sessions();
  const mine = all.filter((s) => s.machine === machine);
  if (!mine.length) return;
  const fresh = all.filter((s) => untracked(s, machine));
  const superseded = supersededItems(machine);
  const gone = closedItems(machine, new Set(mine.map((s) => s.id)), now).filter((t) => !superseded.includes(t));
  const renamed = renamedItems(machine, mine);
  if (!fresh.length && !gone.length && !superseded.length && !renamed.length) return;
  for (const s of fresh) created.add(s.id);
  for (const task of gone) missingSince.delete(task.tab);
  await write("track sessions on the board", [
    ...fresh.map(insertQuery),
    ...renamed.map(renameQuery),
    ...gone.map((t) => doneQuery(t, "Session closed")),
    ...superseded.map((t) => doneQuery(t, "Session linked to another task")),
  ], "herdr");
}
