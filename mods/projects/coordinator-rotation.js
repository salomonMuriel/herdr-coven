// When the window asks a coordinator to rotate (clear its session and start a new shift from its
// notes), and when an unanswered request becomes one of its items. Pure, so tests/projects covers it.
export const ROTATE_AT = 75;
export const QUIET_AFTER_MS = 10 * 60000;
export const ROTATE_ITEM_AFTER_MS = 15 * 60000;

// A footer reading taken before the window's last rotation of the terminal belongs to the old shift.
export function freshCtx(reading, rotatedAt = 0) {
  if (!reading || reading.ctx == null) return null;
  return (reading.at ?? 0) > rotatedAt ? reading.ctx : null;
}

const quiet = (agentStatus, personAt, now) =>
  (agentStatus === "idle" || agentStatus === "done") && now - (personAt || 0) >= QUIET_AFTER_MS;

// "request": ask it now. "end": the episode is over (its context dropped), forget the request.
export function rotationStep({ ctx, askedAt, rotating, agentStatus, personAt, hasNotes, now }) {
  if (!hasNotes || ctx == null) return null;
  if (ctx < ROTATE_AT) return askedAt ? "end" : null;
  if (askedAt || rotating) return null;
  return quiet(agentStatus, personAt, now) ? "request" : null;
}

export const rotateRequest = (ctx) => `Your context is at ${ctx}%. Update now.md, commit, then run hb rotate.`;

export function rotateItem({ terminal, ctx, askedAt, rotating, now }) {
  if (!askedAt || rotating || ctx == null || ctx < ROTATE_AT || now - askedAt < ROTATE_ITEM_AFTER_MS) return null;
  return {
    key: `rotate:${terminal}:${askedAt}`, since: askedAt,
    line: `Your context is at ${ctx}% and you haven't rotated: update now.md, commit, then run hb rotate.`,
  };
}

// hb rotate's label: "<epoch ms>:<Claude Code session id>". The session id makes the label stale
// once /clear starts a new conversation, even if removing it failed.
export function parseRotateLabel(raw) {
  const [at, ...rest] = String(raw ?? "").split(":");
  return { at: Number(at) || 0, session: rest.join(":") };
}

// handledAt: when this window last acted on a rotate label of that terminal.
export function rotationAsked(raw, currentSession, handledAt = 0) {
  const { at, session } = parseRotateLabel(raw);
  if (!at || at <= handledAt) return false;
  return !session || !currentSession || session === currentSession;
}
