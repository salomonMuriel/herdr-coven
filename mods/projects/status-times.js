// When each terminal's agent status last changed. terminals() leaves status_ms out; agents()
// carries the core's time as since, and a status the window sees without either counts from the
// pass that first saw it. Pure apart from the seen map, so tests/projects covers it.

// A terminal missing from a pass or two keeps its remembered time.
const GONE_KEPT_MS = 120000;

// Looking at a done agent turns it idle without a new turn, so the two are one stretch.
const restOf = (status) => (status === "done" ? "idle" : status);
// A new turn or prompt starts a new stretch even when no pass saw the work in between.
const stretchOf = (terminal) => `${restOf(terminal.status)}:${terminal.turn ?? ""}:${terminal.labels?.["herdr.ask"] ?? ""}`;

function remember(seen, terminal, now) {
  const stretch = stretchOf(terminal);
  const known = seen.get(terminal.address);
  // The first stretch seen began before the window looked, so its time is only a lower bound.
  if (!known) seen.set(terminal.address, { stretch, at: now, approx: true });
  else if (known.stretch !== stretch) seen.set(terminal.address, { stretch, at: now, approx: false });
  else if (known.goneAt) seen.set(terminal.address, { ...known, goneAt: undefined });
  return seen.get(terminal.address);
}

// status_approx: status_ms is when the window first saw the status, not when it began.
export function withStatusTimes(terminals, agents, seen, now = Date.now()) {
  const agentOf = new Map(agents.map((agent) => [agent.address, agent]));
  const live = new Set();
  const out = terminals.map((terminal) => {
    if (!terminal.status) return terminal;
    live.add(terminal.address);
    const known = remember(seen, terminal, now);
    if (terminal.status_ms != null) return terminal;
    const agent = agentOf.get(terminal.address);
    if (agent?.since != null && restOf(agent.status) === restOf(terminal.status)) return { ...terminal, status_ms: agent.since };
    return { ...terminal, status_ms: known.at, status_approx: known.approx };
  });
  for (const [address, known] of seen) {
    if (live.has(address)) continue;
    if (!known.goneAt) seen.set(address, { ...known, goneAt: now });
    else if (now - known.goneAt >= GONE_KEPT_MS) seen.delete(address);
  }
  return out;
}
