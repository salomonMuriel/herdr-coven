// Who may sound, toast or push in "Coordinators and my sessions": coordinators, and sessions
// the person started (not by a run). hub/src/herdr_hub/notify_setting.py mirrors this.
import { terminals, panes } from "herdr";
import { sessions } from "./model.js";
import { COORDINATED_LABEL } from "./coordinator-labels.js";
import { RUN_LABEL } from "./terminal-labels.js";
import { notifyMode, EVERYTHING } from "./notify-mode.js";

export function startedByRun(s) {
  const labels = s.labels ?? {};
  return Boolean(labels[RUN_LABEL] || labels[COORDINATED_LABEL] || s.coordinated || s.task?.run_started);
}

export const wantsNotice = (s) => Boolean(s.coordinator) || !startedByRun(s);

// A split pane belongs to its tab's session; a sub-agent has no pane, so it climbs to its parent's.
export function sessionOfTerminal(address, all = sessions()) {
  const parents = new Map(terminals().map((t) => [t.address, t.parent ?? null]));
  const tabs = new Map(panes().filter((p) => p.terminal).map((p) => [p.terminal, p.tab]));
  const seen = new Set();
  for (let current = address; current && !seen.has(current); current = parents.get(current)) {
    seen.add(current);
    const s = all.find((x) => x.terminal === current || (tabs.has(current) && x.tabId === tabs.get(current)));
    if (s) return s;
  }
  return null;
}

// An agent nobody can place still notifies, so a lookup miss never hides a real need.
export function shouldNotify(address, all) {
  if (notifyMode() === EVERYTHING) return true;
  const s = sessionOfTerminal(address, all);
  return !s || wantsNotice(s);
}
