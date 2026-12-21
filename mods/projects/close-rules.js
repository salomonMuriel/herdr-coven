// When a Done task's session may close: pure, so tests/projects covers it.

export const QUIET_MS = 15000;
const BUSY = new Set(["working", "blocked"]);

// The tab's own terminals and their live descendants, by the parent each helper records.
export function terminalTree(own, all) {
  const tree = new Set(own);
  let grew = true;
  while (grew) {
    grew = false;
    for (const terminal of all) {
      if (tree.has(terminal.address) || !tree.has(terminal.parent)) continue;
      tree.add(terminal.address);
      grew = true;
    }
  }
  return all.filter((t) => tree.has(t.address));
}

const quiet = (terminal, now) => !BUSY.has(terminal.status) && now - (terminal.status_ms ?? 0) > QUIET_MS;

// Only the agent's own terminals count: a helper it left running (a background subagent, a dev
// server) is ended with the tab.
export function closable({ status, inView, own, tree, now }) {
  if (BUSY.has(status) || inView) return false;
  const mine = new Set(own);
  return tree.filter((t) => mine.has(t.address)).every((terminal) => quiet(terminal, now));
}
