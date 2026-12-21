// The window's side of a coordinator's rotation: it asks the coordinator to rotate once its
// context is high and the moment is quiet, and after hb rotate it clears the session and sends
// the brief again in the same terminal, so the tab, its labels and its workers' links stay.
import { exec } from "herdr";
import { data } from "./store.js";
import { stateOf } from "./state-line.js";
import { hqRoot, projectSlug, ensureNotesFolder } from "./hq.js";
import { coordinatorBrief } from "./coordinator-brief.js";
import { writeLastShift } from "./coordinator-last-shift.js";
import { hasDraft } from "./coordinator-draft.js";
import { hcWithin, screenOf, setLabel, SEND_TIMEOUT_MS } from "./coordinator-hc.js";
import { freshCtx, rotationStep, rotateItem, rotateRequest, rotationAsked, parseRotateLabel } from "./coordinator-rotation.js";
import { BOARD_PREFIX, ROTATE_LABEL, ROTATE_ASKED_LABEL, PERSON_AT_LABEL } from "./coordinator-labels.js";

// Mirrors SESSION_LABEL in bin/herdr-resume, which /clear updates.
const SESSION_LABEL = "herdr.claude-session";
// When this window last rotated each terminal, so a footer reading of the old shift is ignored.
const rotatedAt = new Map();
// When it last acted on each terminal's rotate label, which can show for another pass.
const handledAt = new Map();
// Terminals cleared whose brief didn't go in, by terminal: the brief to send again. /clear gives the
// session a new id, which ends hb rotate's label, so this is all that remembers it.
const briefOwed = new Map();
// Requests sent from this window, by terminal, for the passes before their label shows up.
const askedHere = new Map();
// Claude Code takes a moment to clear before it accepts the next prompt.
const CLEAR_SETTLE_S = "2";
export const CALLED_OFF = "You were told something after hb rotate, so the window didn't clear this session. Put what changed in now.md, commit, then run hb rotate again.";

const labelTime = (coordinator, key) => Number(coordinator.labels?.[key]) || 0;
const projectOf = (projectId) => data().projects.find((p) => p.id === projectId);
const isIdle = (coordinator) => coordinator.agentStatus === "idle" || coordinator.agentStatus === "done";

export const rotationPending = (coordinator) => briefOwed.has(coordinator.terminal) ||
  rotationAsked(coordinator.labels?.[ROTATE_LABEL], coordinator.labels?.[SESSION_LABEL], handledAt.get(coordinator.terminal));

// Without hq on the machine the coordinator started in a repo, with no now.md to start from.
function hasNotesFolder(project, machine, cwd) {
  const root = hqRoot(machine);
  const slug = projectSlug(project);
  if (!root || !slug || !cwd) return false;
  const folder = `${root}/${slug}`;
  return cwd === folder || cwd.startsWith(`${folder}/`);
}

function rotationState(projectId, coordinator) {
  return {
    terminal: coordinator.terminal,
    ctx: freshCtx(stateOf(coordinator.terminal), rotatedAt.get(coordinator.terminal)),
    askedAt: Math.max(labelTime(coordinator, ROTATE_ASKED_LABEL), askedHere.get(coordinator.terminal) ?? 0),
    rotating: rotationPending(coordinator),
    agentStatus: coordinator.agentStatus,
    personAt: labelTime(coordinator, PERSON_AT_LABEL),
    hasNotes: hasNotesFolder(projectOf(projectId), coordinator.machine, coordinator.cwd),
    now: Date.now(),
  };
}

// The request's line when it is due now. It goes out with the pass's message and is never queued,
// so one that couldn't be sent can't reach a later shift; markAsked records it once sent.
export async function rotateRequestLine(projectId, coordinator) {
  const state = rotationState(projectId, coordinator);
  const step = rotationStep(state);
  if (step === "end") {
    askedHere.delete(coordinator.terminal);
    await setLabel(coordinator.terminal, ROTATE_ASKED_LABEL, "");
  }
  if (step !== "request" || hasDraft(await screenOf(coordinator.terminal))) return null;
  return rotateRequest(state.ctx);
}

export async function markAsked(coordinator) {
  const now = Date.now();
  askedHere.set(coordinator.terminal, now);
  await setLabel(coordinator.terminal, ROTATE_ASKED_LABEL, String(now));
}

export function rotateItems(projectId, coordinator) {
  const item = rotateItem(rotationState(projectId, coordinator));
  return item ? [item] : [];
}

async function send(terminal, text) {
  const result = await hcWithin(["send", terminal, text], SEND_TIMEOUT_MS);
  if (result.code !== 0) throw new Error(result.stderr.trim() || `hc send ${terminal} failed`);
}

async function dropLabels(terminal, keys) {
  const result = await hcWithin(["label", terminal, ...keys.map((key) => `${key}=`)]);
  if (result.code !== 0) console.error(`Couldn't take ${keys.join(", ")} off ${terminal}:`, result.stderr.trim());
}

// "rotated" once the session was cleared and briefed, "called off" when the person spoke to it
// after hb rotate (what they said may not be in now.md). It waits for the turn that ran hb rotate
// to end and for an empty input; a failed send is tried again on the next pass.
export async function rotateIfAsked(projectId, coordinator) {
  if (!isIdle(coordinator)) return null;
  if (briefOwed.has(coordinator.terminal)) return briefAgain(coordinator);
  if (!rotationPending(coordinator)) return null;
  const { at, session } = parseRotateLabel(coordinator.labels?.[ROTATE_LABEL]);
  if (labelTime(coordinator, PERSON_AT_LABEL) > at) {
    handledAt.set(coordinator.terminal, at);
    await dropLabels(coordinator.terminal, [ROTATE_LABEL]);
    return "called off";
  }
  if (hasDraft(await screenOf(coordinator.terminal))) return null;
  const project = projectOf(projectId);
  if (!project) return null;
  const repos = data().subprojects.filter((s) => s.project_id === projectId);
  const notes = await ensureNotesFolder(project, coordinator.machine);
  const written = await writeLastShift(coordinator.machine, notes, { sessionId: session, since: at });
  const missedShift = written ? null : { machine: coordinator.machine };
  const brief = coordinatorBrief(project, repos, coordinator.machine, notes, { shift: true, missedShift });
  // The script can take seconds, time enough for the person to start typing.
  if (hasDraft(await screenOf(coordinator.terminal))) return null;
  await send(coordinator.terminal, "/clear");
  handledAt.set(coordinator.terminal, at);
  rotatedAt.set(coordinator.terminal, Date.now());
  askedHere.delete(coordinator.terminal);
  briefOwed.set(coordinator.terminal, `${BOARD_PREFIX} ${brief}`);
  await exec("sleep", [CLEAR_SETTLE_S]);
  return briefAgain(coordinator);
}

async function briefAgain(coordinator) {
  await send(coordinator.terminal, briefOwed.get(coordinator.terminal));
  briefOwed.delete(coordinator.terminal);
  await dropLabels(coordinator.terminal, [ROTATE_LABEL, ROTATE_ASKED_LABEL]);
  return "rotated";
}
