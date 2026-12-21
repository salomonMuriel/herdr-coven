// When a coordinated worker that stopped without reporting gets nudged, and when it becomes its
// coordinator's item instead. Pure, so tests/projects covers it.
import { SAID_LABEL, saidEntries } from "./coordinator-events.js";
import { NUDGED_LABEL } from "./coordinator-labels.js";

export const IDLE_AFTER_MS = 10 * 60000;
export const NUDGE_TEXT = "[board] You stopped without reporting. If you're finished, hb done; if you're stuck, hb ask; otherwise carry on.";
const LIMIT_LINES = 8;
// An hb ask that ended the worker's turn leaves it waiting; going idle well after it, the worker
// carried on (an answer can also come by hc send, which leaves no mark).
const ASK_ENDS_TURN_MS = 2 * 60000;

export function parseMarks(raw) {
  try {
    const marks = JSON.parse(raw || "{}");
    return marks && typeof marks === "object" && !Array.isArray(marks) ? marks : {};
  } catch {
    return {};
  }
}

export const actedAt = (marks, taskId) => Number(marks?.[taskId]?.acted) || 0;
export const toldAt = (marks, taskId) => Number(marks?.[taskId]?.told) || 0;

export function personSaidSince(s, at) {
  return saidEntries(s?.labels?.[SAID_LABEL]).some((entry) => Number(entry?.at) >= at);
}

// An hb ask that ended the worker's turn and that nobody answered: no tell or accept, and
// nothing the person typed to it, since. A status time that is only when the window first saw
// the status can't tell whether the ask ended the turn, so the ask counts.
export function waitsOnAnswer(task, s, marks) {
  if (task.report_kind !== "ask" || task.status === "done") return false;
  const at = task.reported_at ?? 0;
  if (s?.statusAt != null && !s.statusApprox && s.statusAt - at > ASK_ENDS_TURN_MS) return false;
  return toldAt(marks, task.id) < at && !personSaidSince(s, at);
}

export function nudgedAt(s, remembered = {}) {
  return Math.max(Number(s.labels?.[NUDGED_LABEL]) || 0, remembered[s.terminal] ?? 0);
}

function idleWorker(s, task, marks) {
  if (!s.coordinated || !s.terminal || !task || task.status !== "doing") return false;
  if (s.agentStatus !== "idle" && s.agentStatus !== "done") return false;
  return s.statusAt != null && !waitsOnAnswer(task, s, marks);
}

// "nudge" once it sits 10 min without a nudge since its last report; once nudged, an item for
// the coordinator 10 min after the later of the nudge and its going idle.
export function idleState(s, task, marks, remembered, now) {
  if (!idleWorker(s, task, marks)) return null;
  const nudged = nudgedAt(s, remembered);
  if (nudged <= (task.reported_at ?? 0)) return now - s.statusAt >= IDLE_AFTER_MS ? { kind: "nudge" } : null;
  const since = Math.max(nudged, s.statusAt);
  return now - since >= IDLE_AFTER_MS ? { kind: "escalate", since } : null;
}

// Claude Code's notice when the plan's usage limit stops it, e.g. "You've hit your limit · resets 4pm"
// or "5-hour limit reached ∙ resets 2pm", in the bottom lines of its screen.
const LIMIT_NOTICE = /(hit your|usage) limit|limit reached/i;

export function showsUsageLimit(screen) {
  const tail = (screen ?? "").split("\n").filter((line) => line.trim()).slice(-LIMIT_LINES);
  return tail.some((line) => LIMIT_NOTICE.test(line) && /\bresets?\b/i.test(line));
}

// An idle screen keeps the notice after the limit resets, so the account's 5h reading decides:
// the limit is over once any session's footer shows it below 100% after the notice was seen.
export function limitOver(quota, noticeAt) {
  return quota?.five != null && quota.five < 100 && (quota.at ?? 0) > noticeAt;
}

// Claude Code's prompt once the limit is over, when it was waiting at the notice: "Usage limit
// has reset · enter to continue". Its own "…usage limit has reset. Continue the task…" message,
// typed after the Enter, doesn't match.
const LIMIT_RESET = /limit has reset.*enter to continue/i;

export function showsLimitReset(screen) {
  const tail = (screen ?? "").split("\n").filter((line) => line.trim()).slice(-LIMIT_LINES);
  return tail.some((line) => LIMIT_RESET.test(line));
}

// A board agent (an open task's or a coordinator) sitting at a prompt, not yet pressed for in
// this status stretch: the board presses Enter once per stretch.
export function limitResetDue(s, pressed) {
  if (!s.terminal || s.app !== "claude-code") return false;
  if (!s.coordinator && (!s.task || s.task.status === "done")) return false;
  if (!s.agentStatus || s.agentStatus === "working") return false;
  return pressed.get(s.terminal) !== s.statusAt;
}
