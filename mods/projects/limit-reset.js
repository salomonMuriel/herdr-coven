// When a board agent's screen shows Claude Code's "Usage limit has reset · enter to continue"
// prompt (a machine that slept through the reset), the window of its machine presses Enter once,
// labels the terminal and notes it on the task's card. Each window handles its own machine.
import { self } from "./machines.js";
import { sessions } from "./model.js";
import { setReport } from "./store.js";
import { showsLimitReset, limitResetDue } from "./coordinator-idle.js";
import { hcWithin, screenOf, setLabel, inputHoldsDraft } from "./coordinator-hc.js";

export const CONTINUED_LABEL = "herdr.limit.continued.at";
const NOTE = "Usage limit reset: the board pressed Enter to continue";

// Terminals pressed for, with the status stretch (statusAt) they were in.
const pressed = new Map();

// Throws once at the end, with every session that failed, so one failure doesn't skip the rest.
export async function continueAfterLimitReset() {
  const machine = self();
  if (!machine) return;
  const failed = [];
  for (const s of sessions().filter((s) => s.machine === machine && limitResetDue(s, pressed))) {
    try {
      await continueSession(s);
    } catch (error) {
      failed.push(`${s.title}: ${error.message ?? error}`);
    }
  }
  if (failed.length) throw new Error(failed.join("\n"));
}

async function continueSession(s) {
  if (!showsLimitReset(await screenOf(s.terminal))) return;
  // Enter would send what the person is typing.
  if (await inputHoldsDraft(s.terminal, false)) return;
  const result = await hcWithin(["keys", s.terminal, "enter"]);
  if (result.code !== 0) throw new Error(result.stderr.trim() || `hc keys ${s.terminal} failed`);
  pressed.set(s.terminal, s.statusAt);
  await setLabel(s.terminal, CONTINUED_LABEL, String(Date.now()));
  await note(s);
}

// Only a card in progress gets the note: a question or a finished report stays.
function note(s) {
  if (!s.task) {
    console.log(`${s.title}: ${NOTE}`);
    return null;
  }
  if (s.task.status !== "doing" || s.task.report_kind === "ask") return null;
  return setReport(s.task.id, NOTE, "note", "herdr");
}
