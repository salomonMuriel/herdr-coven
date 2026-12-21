// The window nudges a coordinated worker that stopped without reporting, once, before its
// coordinator hears of it (coordinator-idle.js decides when).
import { idleState, showsUsageLimit, limitOver, NUDGE_TEXT } from "./coordinator-idle.js";
import { hcWithin, screenOf, setLabel, SEND_TIMEOUT_MS } from "./coordinator-hc.js";
import { NUDGED_LABEL } from "./coordinator-labels.js";
import { latestQuota } from "./state-line.js";

// Nudges sent from this window, by terminal, for the passes before their label shows up.
export const nudgedHere = {};
// Workers whose screen showed the usage limit notice, by terminal: the idle stretch and when.
const limitNotices = new Map();

export async function nudgeIdleWorkers(projectId, all, marks, now = Date.now()) {
  const workers = all.filter((s) => s.coordinated && s.terminal && s.task?.project_id === projectId);
  for (const s of workers) {
    if (idleState(s, s.task, marks, nudgedHere, now)?.kind !== "nudge") continue;
    if (await stoppedOnLimit(s)) continue;
    const sent = await hcWithin(["send", s.terminal, NUDGE_TEXT], SEND_TIMEOUT_MS);
    if (sent.code !== 0) continue;
    nudgedHere[s.terminal] = Date.now();
    try {
      await setLabel(s.terminal, NUDGED_LABEL, String(nudgedHere[s.terminal]));
    } catch (error) {
      console.error(`Couldn't label the nudge on ${s.terminal}:`, error);
    }
  }
}

// The screen is read once per idle stretch; after that only the account's quota reading counts.
async function stoppedOnLimit(s) {
  const notice = limitNotices.get(s.terminal);
  if (notice?.idleSince === s.statusAt) return !limitOver(latestQuota(), notice.at);
  if (!showsUsageLimit(await screenOf(s.terminal))) {
    limitNotices.delete(s.terminal);
    return false;
  }
  limitNotices.set(s.terminal, { idleSince: s.statusAt, at: Date.now() });
  return true;
}
