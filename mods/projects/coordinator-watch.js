// The window of a coordinator's machine keeps it informed: it labels the coordinator's and its
// workers' terminals (so the hub leaves the workers to it), stamps each pass on the coordinator
// for the hub, nudges workers that stopped without a report, sends the coordinator what happened
// and what still waits on it, and rotates it when its context is high (coordinator-rotate.js). Messages wait while the coordinator is blocked on a
// prompt or holds something typed in its input.
import { notify, run, shared, setShared } from "herdr";
import { data } from "./store.js";
import { sessions } from "./model.js";
import { self } from "./machines.js";
import { momentsOf, newMoments } from "./coordinator-events.js";
import { openItems, reminderPlan, rememberItems, boardMessage, freshLine } from "./coordinator-items.js";
import { withPendingCalls } from "./coordinator-calls.js";
import { parseMarks } from "./coordinator-idle.js";
import { nudgeIdleWorkers, nudgedHere } from "./coordinator-nudges.js";
import { hcWithin, inputHoldsDraft, setLabel, SEND_TIMEOUT_MS } from "./coordinator-hc.js";
import { webAnswers } from "./coordinator-web.js";
import { COORDINATOR_LABEL, COORDINATED_LABEL, BOARD_PREFIX, ACTED_LABEL, WATCH_AT_LABEL, PERSON_AT_LABEL, coordinatorTabName } from "./coordinator-labels.js";
import { eachApart } from "./each-apart.js";
import { rotateIfAsked, rotateRequestLine, rotateItems, rotationPending, markAsked, CALLED_OFF } from "./coordinator-rotate.js";

const SEEN_KEY = "projects.coordinatorSeen";
const OUTBOX_KEY = "projects.coordinatorOutbox";
const ITEMS_KEY = "projects.coordinatorItems";
const HINT = "hb board shows the board, hb tell <id> answers an agent, hb ask <id> \"<question>\" passes a task on to the person.";
// Messages wait for an empty input however long it takes. Past this the person is told once.
const DRAFT_NOTICE_MS = 5 * 60000;
const heldSince = new Map();
const noticed = new Set();
// Sessions can show a removed label for another pass.
const takenWebAnswers = new Set();
// Events sent while the coordinator worked, by project: if that turn ends in hb rotate, /clear
// takes them before they were acted on, so they go to the new shift again.
const sentWhileWorking = new Map();

export async function watchCoordinators() {
  const machine = self();
  if (!machine) return;
  const all = sessions();
  const live = (data().coordinators ?? [])
    .filter((c) => c.machine === machine)
    .map((row) => ({ projectId: row.project_id, coordinator: all.find((s) => s.coordinator === row.project_id) }))
    .filter(({ coordinator }) => coordinator?.terminal);
  for (const { coordinator } of live) await stamp(coordinator);
  await eachApart(live, ({ projectId }) => projectName(projectId), ({ projectId, coordinator }) => watchCoordinator(projectId, coordinator, all));
}

const projectName = (projectId) => data().projects.find((p) => p.id === projectId)?.name ?? projectId;

async function watchCoordinator(projectId, coordinator, all) {
  nameTab(projectId, coordinator);
  await labelTerminals(projectId, coordinator, all);
  const marks = parseMarks(coordinator.labels?.[ACTED_LABEL]);
  await nudgeIdleWorkers(projectId, all, marks);
  queueMoments(projectId, all);
  await queueWebAnswers(projectId, coordinator);
  if (!(await rotate(projectId, coordinator))) {
    const items = [...openItems({ projectId, tasks: data().tasks, sessions: all, marks, nudged: nudgedHere }), ...rotateItems(projectId, coordinator)];
    await deliver(projectId, coordinator, items, await rotateRequest(projectId, coordinator));
  }
  // Sends can take minutes; stamping again keeps the hub from taking a slow pass for a stop.
  await stamp(coordinator);
}

// True while a rotation is under way: messages wait, so /clear can't take them, and once it is
// done whatever is still open, and the events its last turn got, go to the new session as new.
async function rotate(projectId, coordinator) {
  if (!rotationPending(coordinator)) {
    if (coordinator.agentStatus === "idle" || coordinator.agentStatus === "done") sentWhileWorking.delete(projectId);
    return false;
  }
  try {
    const outcome = await rotateIfAsked(projectId, coordinator);
    if (outcome === "called off") queue(projectId, [CALLED_OFF]);
    if (outcome === "rotated") afterRotation(projectId);
  } catch (error) {
    console.error(`Couldn't rotate the coordinator in ${coordinator.terminal}:`, error);
  }
  return true;
}

function afterRotation(projectId) {
  setShared(ITEMS_KEY, { ...(shared(ITEMS_KEY) ?? {}), [projectId]: {} });
  const outbox = shared(OUTBOX_KEY) ?? {};
  setShared(OUTBOX_KEY, { ...outbox, [projectId]: [...(sentWhileWorking.get(projectId) ?? []), ...(outbox[projectId] ?? [])] });
  sentWhileWorking.delete(projectId);
}

async function rotateRequest(projectId, coordinator) {
  try {
    return await rotateRequestLine(projectId, coordinator);
  } catch (error) {
    console.error(`Couldn't check whether the coordinator in ${coordinator.terminal} should rotate:`, error);
    return null;
  }
}

async function stamp(coordinator) {
  try {
    await setLabel(coordinator.terminal, WATCH_AT_LABEL, String(Date.now()));
  } catch (error) {
    console.error(`Couldn't stamp the watch on ${coordinator.terminal}:`, error);
  }
}

async function setLabelOnce(s, key, value) {
  if ((s.labels?.[key] ?? "") !== value) await setLabel(s.terminal, key, value);
}

// Tab names live in the machine's core doc, so both windows see the rename.
function nameTab(projectId, coordinator) {
  const project = data().projects.find((p) => p.id === projectId);
  const name = coordinatorTabName(project);
  if (project && coordinator.ownTitle !== name) run("tab.rename", { id: coordinator.tabId, name });
}

async function labelTerminals(projectId, coordinator, all) {
  await setLabelOnce(coordinator, COORDINATOR_LABEL, projectId);
  for (const s of all.filter((x) => x.terminal && x.task?.project_id === projectId)) {
    await setLabelOnce(s, COORDINATED_LABEL, s.coordinated ? projectId : "");
  }
}

function queueMoments(projectId, all) {
  const seen = shared(SEEN_KEY) ?? {};
  const { lines, seen: keys } = newMoments(momentsOf(projectId, data().tasks, all, data().proposals), seen[projectId]);
  setShared(SEEN_KEY, { ...seen, [projectId]: keys });
  queue(projectId, lines);
}

function queue(projectId, lines) {
  if (!lines.length) return;
  const outbox = shared(OUTBOX_KEY) ?? {};
  setShared(OUTBOX_KEY, { ...outbox, [projectId]: [...(outbox[projectId] ?? []), ...lines] });
}

// Queued before the label goes, so a removal that fails after taking effect can't lose a line;
// takenWebAnswers keeps a label that outlives it from being queued twice.
async function queueWebAnswers(projectId, coordinator) {
  const answers = webAnswers(coordinator.labels);
  if (!answers.length) return;
  const fresh = answers.filter(({ key }) => !takenWebAnswers.has(key));
  for (const { key } of fresh) takenWebAnswers.add(key);
  queue(projectId, fresh.map(({ line }) => line));
  // An answer from the page is the person speaking, which keeps a rotation from interrupting them.
  const spoke = fresh.length ? [`${PERSON_AT_LABEL}=${Date.now()}`] : [];
  const result = await hcWithin(["label", coordinator.terminal, ...answers.map(({ key }) => `${key}=`), ...spoke]);
  if (result.code !== 0) console.error(`Couldn't take the web answers off ${coordinator.terminal}:`, result.stderr.trim());
}

function rememberSent(projectId, items, sent) {
  const memory = shared(ITEMS_KEY) ?? {};
  setShared(ITEMS_KEY, { ...memory, [projectId]: rememberItems(memory[projectId], items, sent) });
}

// New moments and items go at once; reminders of what is still open wait until it isn't working.
// rotation: the request to rotate, sent with the rest but never queued.
async function deliver(projectId, coordinator, items, rotation) {
  const events = (shared(OUTBOX_KEY) ?? {})[projectId] ?? [];
  const plan = reminderPlan(items, (shared(ITEMS_KEY) ?? {})[projectId], Date.now(), coordinator.agentStatus !== "working");
  const fresh = await withPendingCalls(plan.fresh);
  const lines = [...events, ...fresh.map(freshLine), ...(rotation ? [rotation] : [])];
  const message = boardMessage(lines, plan.still, BOARD_PREFIX, HINT);
  if (!message || coordinator.agentStatus === "blocked" || (await holdsDraft(projectId, coordinator))) {
    rememberSent(projectId, items, {});
    return;
  }
  const result = await hcWithin(["send", coordinator.terminal, message], SEND_TIMEOUT_MS);
  if (result.code !== 0) {
    rememberSent(projectId, items, {});
    return;
  }
  heldSince.delete(projectId);
  noticed.delete(projectId);
  rememberSent(projectId, items, plan);
  if (coordinator.agentStatus === "working") sentWhileWorking.set(projectId, [...(sentWhileWorking.get(projectId) ?? []), ...events]);
  if (rotation) await markAsked(coordinator).catch((error) => console.error(`Couldn't record the rotate request on ${coordinator.terminal}:`, error));
  const outbox = shared(OUTBOX_KEY) ?? {};
  setShared(OUTBOX_KEY, { ...outbox, [projectId]: (outbox[projectId] ?? []).slice(events.length) });
}

// hc send itself waits a minute after the person's last key; this covers a draft left longer.
async function holdsDraft(projectId, coordinator) {
  if (!(await inputHoldsDraft(coordinator.terminal, coordinator.agentStatus === "working"))) {
    heldSince.delete(projectId);
    noticed.delete(projectId);
    return false;
  }
  if (!heldSince.has(projectId)) heldSince.set(projectId, Date.now());
  if (Date.now() - heldSince.get(projectId) >= DRAFT_NOTICE_MS && !noticed.has(projectId)) {
    noticed.add(projectId);
    notify({ title: `${projectName(projectId)} coordinator: board messages are waiting`, body: "They go in once its input is sent or cleared." });
  }
  return true;
}
