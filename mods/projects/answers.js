// The person's Accept and Send back from the window, sent as the web page sends them
// (hub/src/herdr_hub/web_projects.py): to the project's live coordinator, else to the task's agent.
// Overlays have their requests cancelled once closed, so every answer is queued and the
// sidebar runs it (runQueuedAnswers).
import { notify, shared, setShared } from "herdr";
import { data, patchLocal, requestPull } from "./store.js";
import { transaction } from "./db.js";
import { sessions } from "./model.js";
import { isAgent } from "./overview.js";
import { taskName } from "./coordinator-events.js";
import { hcWithin, SEND_TIMEOUT_MS } from "./coordinator-hc.js";
import { BOARD_PREFIX, COORDINATOR_PREFIX, WATCH_AT_LABEL, WEB_ANSWER_PREFIX } from "./coordinator-labels.js";
import { answerKey } from "./accept-list.js";

const QUEUE_KEY = "projects.answerQueue";
const STATE_KEY = "projects.answers";
// Mirrors watch_stale_seconds' default in hub/src/herdr_hub/config.py.
const WATCH_STALE_MS = 120000;
// Mirrors MERGE_MESSAGE in hub/src/herdr_hub/web_projects.py.
const MERGE_MESSAGE = `${COORDINATOR_PREFIX} The person accepted this task. Rebase on the default branch if needed, merge your branch into it and push, then run hb done with the merge commit. Don't deploy.`;

let sequence = 0;

export const answerState = (task) => (shared(STATE_KEY) ?? {})[answerKey(task)] ?? null;

function setAnswerState(key, state) {
  const states = { ...(shared(STATE_KEY) ?? {}) };
  if (state) states[key] = state;
  else delete states[key];
  setShared(STATE_KEY, states);
}

// kind: "accept" or "send-back", which takes the note.
export function queueAnswer(task, kind, note = "") {
  if (answerState(task)) return;
  setAnswerState(answerKey(task), { state: "sending" });
  setShared(QUEUE_KEY, [...(shared(QUEUE_KEY) ?? []), { taskId: task.id, key: answerKey(task), kind, note }]);
}

export async function runQueuedAnswers() {
  const queue = shared(QUEUE_KEY) ?? [];
  if (!queue.length) return;
  setShared(QUEUE_KEY, []);
  for (const answer of queue) await runAnswer(answer);
}

async function runAnswer({ taskId, key, kind, note }) {
  const task = data().tasks.find((t) => t.id === taskId);
  try {
    if (!task) throw new Error("The task is gone");
    const result = kind === "accept" ? await accept(task) : await sendBack(task, note);
    setAnswerState(key, { state: "sent", text: result });
  } catch (error) {
    setAnswerState(key, null);
    const verb = kind === "accept" ? "accept" : "send back";
    notify({ title: `Couldn't ${verb} ${task?.title ?? "the task"}`, body: String(error.message ?? error), level: "error" });
  }
}

async function accept(task) {
  if (task.status !== "review") throw new Error("It isn't in Review");
  if (await tellCoordinator(task.project_id, `The person accepted ${taskName(task)} in the Overview. Run hb accept ${task.id}.`)) return "Sent to the coordinator";
  const agent = taskAgent(task);
  if (!agent) throw new Error("Its agent isn't running to merge it. Approve it on its card to move it to Done.");
  await setAccepted(task.id, true);
  try {
    await hcOrThrow(["send", agent.terminal, MERGE_MESSAGE], SEND_TIMEOUT_MS);
  } catch (error) {
    await setAccepted(task.id, false);
    throw error;
  }
  return "Accepted; its agent merges it";
}

async function sendBack(task, note) {
  await setAccepted(task.id, false);
  if (await tellCoordinator(task.project_id, `The person sent ${taskName(task)} back from the Overview: ${note}`)) return "Sent to the coordinator";
  const agent = taskAgent(task);
  if (!agent) throw new Error("It has no live agent or coordinator to take it");
  await hcOrThrow(["send", agent.terminal, note], SEND_TIMEOUT_MS);
  return "Sent to its agent";
}

// A watched coordinator gets the line with the watch's other messages, so it waits out a
// draft; without a fresh watch stamp it goes in straight away.
async function tellCoordinator(projectId, text) {
  const coordinator = sessions().find((s) => s.coordinator === projectId && s.terminal);
  if (!coordinator) return false;
  if (watched(coordinator)) await hcOrThrow(["label", coordinator.terminal, `${WEB_ANSWER_PREFIX}${answerStamp()}=${text}`]);
  else await hcOrThrow(["send", coordinator.terminal, `${BOARD_PREFIX} ${text}`], SEND_TIMEOUT_MS);
  return true;
}

function watched(coordinator) {
  const at = Number(coordinator.labels?.[WATCH_AT_LABEL]);
  return Number.isFinite(at) && at > 0 && Date.now() - at < WATCH_STALE_MS;
}

// Epoch nanoseconds, as the hub stamps its answers; the sequence keeps two in one ms apart.
function answerStamp() {
  sequence = (sequence + 1) % 1000000;
  return `${Date.now()}${String(sequence).padStart(6, "0")}`;
}

const taskAgent = (task) => sessions().find((s) => s.task?.id === task.id && isAgent(s)) ?? null;

async function hcOrThrow(args, timeout) {
  const result = await hcWithin(args, timeout);
  if (result.code !== 0) throw new Error(result.stderr.trim() || `hc ${args[0]} ${args[1]} failed`);
}

async function setAccepted(taskId, accepted) {
  const query = accepted ? "update tasks set accepted_at = now(), updated_at = now() where id = $1" : "update tasks set accepted_at = null where id = $1";
  await transaction([[query, [taskId]]], "person");
  patchLocal("tasks", taskId, { accepted });
  requestPull();
}
