// Marks every terminal of a session a run started (split panes and sub-agents too), so the hub,
// which sees only terminal labels, leaves them out of phone pushes in "Coordinators and my
// sessions". Never cleared: a run's worker stays one in Review. Each window labels its own
// machine's terminals.
import { terminals } from "herdr";
import { sessions } from "./model.js";
import { self } from "./machines.js";
import { setLabel, RUN_LABEL } from "./terminal-labels.js";
import { sessionOfTerminal } from "./notify-rule.js";

const isRunWorker = (s) => !s.coordinator && (s.coordinated || Boolean(s.task?.run_started) || Boolean(s.labels?.[RUN_LABEL]));

export async function labelRunSessions() {
  const machine = self();
  if (!machine) return;
  const all = sessions();
  for (const terminal of terminals()) {
    if (terminal.labels?.[RUN_LABEL] || terminal.state === "finished") continue;
    const s = sessionOfTerminal(terminal.address, all);
    if (s && s.machine === machine && isRunWorker(s)) await setLabel(terminal.address, RUN_LABEL, "1");
  }
}
