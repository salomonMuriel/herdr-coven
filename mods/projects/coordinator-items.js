// What waits on a coordinator, read from the board and the terminals on every pass rather than
// remembered, so a lost message or a restarted window can't drop it: a worker's question or failed
// start, a finished task in Review, a plan or other prompt waiting, a worker idle after its nudge.
// An item closes when its condition clears, or once the coordinator's hb tell, hb accept or
// hb ask touched its task after it opened. Pure, so tests/projects covers it.
import { taskName } from "./coordinator-events.js";
import { actedAt, personSaidSince, idleState } from "./coordinator-idle.js";

const PLAN_AFTER_MS = 15000;
const BLOCKED_AFTER_MS = 120000;
export const FIRST_REMINDER_MS = 10 * 60000;
export const REMINDER_EVERY_MS = 30 * 60000;
// A session that drops out of the list for a pass or two isn't sent as new when it returns.
const GONE_KEPT_MS = 120000;
const PROMPT_LABEL = { plan: "a plan approval", question: "a question", permission: "a permission prompt" };
// autostart.js writes this ask when a run can't start a task; it holds while the task is To do.
const FAILED_START = "Couldn't start in the run: ";

// Mirrors SESSION_LABEL in bin/herdr-resume.
const SESSION_LABEL = "herdr.claude-session";

const agentHint = (s) => (s?.terminal ? ` Agent ${s.terminal}.` : "");

function askItem(task, s) {
  if (task.report_kind !== "ask" || task.status === "done" || !task.report) return null;
  if (task.report.startsWith(FAILED_START) && task.status !== "todo") return null;
  const since = task.reported_at ?? 0;
  if (personSaidSince(s, since)) return null;
  return { key: `ask:${task.id}:${since}`, taskId: task.id, since, line: `${taskName(task)} asks: ${task.report}${agentHint(s)}` };
}

function reviewItem(task) {
  if (task.report_kind !== "done" || task.status !== "review") return null;
  const since = task.reported_at ?? 0;
  const report = task.report ? `: ${task.report}` : ".";
  return { key: `review:${task.id}:${since}`, taskId: task.id, since, line: `${taskName(task)} finished and waits in Review${report}` };
}

function blockedItem(s, now) {
  if (s.agentStatus !== "blocked") return null;
  const since = s.statusAt ?? 0;
  const base = { key: `blocked:${s.terminal}:${since}`, taskId: s.task.id, since };
  if (s.ask === "plan") {
    if (now - since < PLAN_AFTER_MS) return null;
    return { ...base, line: `${taskName(s.task)} has a plan waiting for your approval. Read it with hc read ${s.terminal} --lines 400, check it against the spec, then answer the prompt with hc keys ${s.terminal} <key>.` };
  }
  if (now - since < BLOCKED_AFTER_MS) return null;
  const waits = `${taskName(s.task)} is blocked on ${PROMPT_LABEL[s.ask] ?? "a prompt"}.`;
  if (s.ask === "question") return { ...base, line: `${waits} Read it with hc read ${s.terminal}.` };
  return {
    ...base,
    line: `${waits} Read the dialog with hc read ${s.terminal} and answer it with hc keys ${s.terminal} <key>.`,
    call: { machine: s.machine, cwd: s.cwd, sessionId: s.labels?.[SESSION_LABEL] ?? "" },
  };
}

// Fresh lines carry the item's detail (a blocked call); reminders keep to the line.
export const freshLine = (item) => (item.detail ? `${item.line}\n${item.detail}` : item.line);

function idleItem(s, marks, nudged, now) {
  const state = idleState(s, s.task, marks, nudged, now);
  if (state?.kind !== "escalate") return null;
  return {
    key: `idle:${s.terminal}:${state.since}`, taskId: s.task.id, since: state.since,
    line: `${taskName(s.task)} stopped without reporting and is still idle 10 minutes after the board nudged it. Read it with hc read ${s.terminal}.`,
  };
}

// nudged: the window's own record of nudges whose label hasn't shown up on the terminal yet.
export function openItems({ projectId, tasks, sessions, marks = {}, nudged = {}, now = Date.now() }) {
  const mine = sessions.filter((s) => s.terminal && s.task?.project_id === projectId);
  const sessionOf = new Map(mine.map((s) => [s.task.id, s]));
  // A session the person runs without the coordinator is his: his answers there don't show here.
  const theirs = (task) => !sessionOf.has(task.id) || sessionOf.get(task.id).coordinated;
  const items = [];
  for (const task of tasks.filter((t) => t.project_id === projectId && theirs(t))) items.push(askItem(task, sessionOf.get(task.id)), reviewItem(task));
  for (const s of mine.filter((x) => x.coordinated)) items.push(blockedItem(s, now), idleItem(s, marks, nudged, now));
  return items.filter((item) => item && actedAt(marks, item.taskId) < item.since);
}

const dueAt = (m) => (m.remindedAt ? m.remindedAt + REMINDER_EVERY_MS : m.sentAt + FIRST_REMINDER_MS);

// fresh: items never sent, sent at once. still: when any sent item is due a reminder and the
// coordinator may be reminded, every sent item, together.
export function reminderPlan(items, memory = {}, now = Date.now(), canRemind = true) {
  const fresh = items.filter((item) => !memory[item.key]);
  const known = items.filter((item) => memory[item.key]);
  const due = canRemind && known.some((item) => now >= dueAt(memory[item.key]));
  return { fresh, still: due ? known : [] };
}

// The memory after a pass; sent is the plan that went out, or nothing when no message did.
export function rememberItems(memory = {}, items, sent = {}, now = Date.now()) {
  const open = new Set(items.map((item) => item.key));
  const next = {};
  for (const [key, entry] of Object.entries(memory)) {
    const { goneAt, ...kept } = entry;
    if (open.has(key)) next[key] = kept;
    else if (now - (goneAt ?? now) < GONE_KEPT_MS) next[key] = { ...kept, goneAt: goneAt ?? now };
  }
  for (const item of sent.fresh ?? []) next[item.key] = { sentAt: now };
  for (const item of sent.still ?? []) next[item.key] = { ...next[item.key], remindedAt: now };
  return next;
}

export function boardMessage(lines, still, prefix, hint) {
  const parts = [...lines];
  if (still.length) parts.push(`Still open:\n${still.map((item) => `- ${item.line}`).join("\n")}`);
  return parts.length ? `${prefix} ${parts.join("\n")}\n(${hint})` : "";
}
