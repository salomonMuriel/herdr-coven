// The sidebar copy keeps the shared data fresh. It pulls on start, when the window comes to
// the front, when another copy asks, and after any write made on this machine. Nothing pulls
// on a timer.
// After a write here (the window's own, or hb's and task-cleanup's through `projects.wrote`)
// it tells the other windows to pull.
// On start and when the window comes forward it also brings this machine to the latest deploy.
// While an active run has work on this machine it tries every minute to start what is Ready,
// reading merges from git and touching the board only to claim a task.
// Every 10 seconds it also closes this machine's Done sessions, cleans up after its Done
// tasks, comments on the GitHub issues they came from, and passes on to a coordinator what
// changed in its project, all from the last pull, and keeps a work item on the board for
// each of its agent sessions in a project that has no task (work-items.js).
// Each pull also reads the hub's last nightly cleanup for the sidebar.
// It also labels its sessions that runs started (herdr.run), for the hub's phone pushes.
// Every 5 seconds it resumes Claude Code in this machine's terminals that lost it (resume.js),
// and every 30 it presses Enter at a usage-limit-reset prompt there (limit-reset.js).
// It records whether the window is in front, so the hub only sends phone alerts when it isn't.
// Both windows run this, so each writes only for sessions on its own machine; jobs that
// belong to no machine run on the hub service.
import { window, notify } from "herdr";
import { pull, pullRequestedAt, runQueuedWrites } from "./store.js";
import { runQueuedAnswers } from "./answers.js";
import { wroteAt } from "./db.js";
import { refreshMachines, self } from "./machines.js";
import { nudgeOthers } from "./nudge.js";
import { ensureIcons } from "./icons.js";
import { runQueuedStarts } from "./actions.js";
import { keepCurrent, clearVersionError, isUpdating } from "./version.js";
import { runAutoStart } from "./autostart.js";
import { runCleanup } from "./cleanup.js";
import { closeFinishedSessions } from "./close-sessions.js";
import { passGate } from "./pass-gate.js";
import { commentOnDoneIssues } from "./issue-comments.js";
import { hasRunWorkOn } from "./runs.js";
import { runQueuedRuns } from "./run-actions.js";
import { refreshCleanupRun } from "./cleanup-runs.js";
import { recordWindow, forgetWindowWrite } from "./presence.js";
import { notePresence } from "./away.js";
import { watchCoordinators } from "./coordinator-watch.js";
import { deliverHeldMessages } from "./held-messages.js";
import { runPendingCloses } from "./pending-closes.js";
import { runPendingDeletes } from "./delete-task.js";
import { resumeLostSessions } from "./resume.js";
import { continueAfterLimitReset } from "./limit-reset.js";
import { trackWorkItems } from "./work-items.js";
import { releaseStrandedReviews } from "./stranded-reviews.js";
import { labelRunSessions } from "./run-labels.js";

const AUTO_START_INTERVAL = 60000;
const CLEANUP_INTERVAL = 10000;
// exec's own cap: a pass still running after this never will.
const CLEANUP_DEADLINE_MS = 10 * 60000;
const RESUME_INTERVAL = 5000;
const LIMIT_RESET_INTERVAL = 30000;

export function startLeader(cx) {
  const state = { lastPull: 0, toldAt: wroteAt(), wasActive: false, pulling: false, autoStartError: null, coordinatorError: null, resumeError: null, limitResetError: null, workError: null, runLabelError: null, watching: false };
  const run = (cx) => {
    if (state.pulling) return;
    state.pulling = true;
    cx.spawn(async (cx) => {
      await pull();
      state.lastPull = Date.now();
      await refreshCleanupRun();
      try { await ensureIcons(); } catch { /* the image arrives on a later pull */ }
      await autoStart(state);
      state.pulling = false;
      cx.notify();
    });
  };
  const catchUp = (cx, fresh) => {
    if (fresh) clearVersionError();
    cx.spawn(async (cx) => {
      await keepCurrent();
      cx.notify();
    });
  };
  cx.spawn(async (cx) => {
    try { await refreshMachines(); } catch { /* config missing: the sidebar says so */ }
    try { await releaseStrandedReviews(); } catch (error) { notify({ title: "Couldn't move stranded code reviews to Review", body: String(error.message ?? error), level: "error" }); }
    run(cx);
    catchUp(cx, true);
  });
  cx.timer.every(2000, (cx) => {
    const active = Boolean(window()?.active);
    notePresence(active);
    runPendingCloses();
    cx.spawn(runPendingDeletes);
    cx.spawn(async () => {
      try { await recordWindow(active); } catch { forgetWindowWrite(); }
    });
    const cameForward = active && !state.wasActive;
    state.wasActive = active;
    const wrote = wroteAt();
    if (wrote > state.toldAt) {
      state.toldAt = wrote;
      cx.spawn(nudgeOthers);
    }
    if (cameForward || pullRequestedAt() > state.lastPull || wrote > state.lastPull) run(cx);
    if (cameForward || isUpdating()) catchUp(cx, cameForward);
  });
  // Waiting tasks start without a pull: merges are read from git, and a claim checks the board.
  cx.timer.every(AUTO_START_INTERVAL, (cx) => {
    if (state.pulling || !hasRunWorkOn(self())) return;
    cx.spawn(async (cx) => {
      await autoStart(state);
      cx.notify();
    });
  });
  const cleaning = passGate(CLEANUP_DEADLINE_MS);
  cx.timer.every(CLEANUP_INTERVAL, (cx) => {
    cx.spawn(async () => coordinators(state));
    cx.spawn(async () => workItems(state));
    cx.spawn(async () => runLabels(state));
    closeSessions();
    const pass = cleaning.enter();
    if (!pass) return;
    if (pass.stalled) notify({ title: "Cleanup pass stalled", body: "The last one never finished; started a new one.", level: "warning" });
    cx.spawn(async () => {
      try {
        await runCleanup();
        await commentOnDoneIssues();
      } finally { cleaning.leave(pass); }
    });
  });
  let resuming = false;
  cx.timer.every(RESUME_INTERVAL, (cx) => {
    if (resuming) return;
    resuming = true;
    cx.spawn(async () => {
      try { await resumes(state); } finally { resuming = false; }
    });
  });
  const continuing = passGate(CLEANUP_DEADLINE_MS);
  cx.timer.every(LIMIT_RESET_INTERVAL, (cx) => {
    const pass = continuing.enter();
    if (!pass) return;
    cx.spawn(async () => {
      try { await limitResets(state); } finally { continuing.leave(pass); }
    });
  });
  let writing = false;
  cx.timer.every(400, (cx) => {
    if (writing) return;
    writing = true;
    cx.spawn(async () => {
      try { await runQueuedWrites(); } finally { writing = false; }
    });
  });
  let answering = false;
  cx.timer.every(400, (cx) => {
    if (answering) return;
    answering = true;
    cx.spawn(async () => {
      try { await runQueuedAnswers(); } finally { answering = false; }
    });
  });
  let starting = false;
  cx.timer.every(400, (cx) => {
    if (starting) return;
    starting = true;
    cx.spawn(async () => {
      try {
        await runQueuedRuns();
        await runQueuedStarts();
      } finally { starting = false; }
    });
  });
  cx.timer.every(300000, (cx) => cx.spawn(refreshMachinesLogged));
}

// Apart from the async cleanup pass, so a pass stuck on a call can't keep Done sessions open.
function closeSessions() {
  try {
    closeFinishedSessions();
  } catch (error) {
    console.error("Couldn't close finished sessions:", error);
  }
}

// The sidebar already shows a missing config, so a failed periodic refresh only goes to the log.
async function refreshMachinesLogged() {
  try {
    await refreshMachines();
  } catch (error) {
    console.error("Couldn't refresh machines:", error);
  }
}

// Says once when starting run tasks breaks, not on every pass that hits the same error.
async function autoStart(state) {
  try {
    await runAutoStart();
    state.autoStartError = null;
  } catch (error) {
    const message = String(error.message ?? error);
    if (message !== state.autoStartError) notify({ title: "Runs can't start tasks", body: message, level: "error" });
    state.autoStartError = message;
  }
}

async function coordinators(state) {
  if (state.watching) return;
  state.watching = true;
  try {
    await watchCoordinators();
    state.coordinatorError = null;
  } catch (error) {
    const message = String(error.message ?? error);
    if (message !== state.coordinatorError) notify({ title: "Couldn't update the coordinator", body: message, level: "error" });
    state.coordinatorError = message;
  }
  try {
    await deliverHeldMessages();
  } catch (error) {
    console.error("Couldn't send held messages:", error);
  } finally {
    state.watching = false;
  }
}

async function workItems(state) {
  try {
    await trackWorkItems();
    state.workError = null;
  } catch (error) {
    const message = String(error.message ?? error);
    if (message !== state.workError) notify({ title: "Couldn't track sessions on the board", body: message, level: "error" });
    state.workError = message;
  }
}

async function runLabels(state) {
  try {
    await labelRunSessions();
    state.runLabelError = null;
  } catch (error) {
    const message = String(error.message ?? error);
    if (message !== state.runLabelError) console.error("Couldn't label run sessions:", message);
    state.runLabelError = message;
  }
}

async function limitResets(state) {
  try {
    await continueAfterLimitReset();
    state.limitResetError = null;
  } catch (error) {
    const message = String(error.message ?? error);
    if (message !== state.limitResetError) notify({ title: "Couldn't continue after a usage limit reset", body: message, level: "error" });
    state.limitResetError = message;
  }
}

async function resumes(state) {
  try {
    await resumeLostSessions();
    state.resumeError = null;
  } catch (error) {
    const message = String(error.message ?? error);
    if (message !== state.resumeError) notify({ title: "Couldn't resume a session", body: message, level: "error" });
    state.resumeError = message;
  }
}
