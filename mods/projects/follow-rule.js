// Which rail mark the sidebar moves to when the conversation on screen changes.
export const RAIL_HOLD_MS = 5000;

// Changes when the person moves to another session, or theirs lands in another project.
export const followKey = (session) => (session ? `${session.id}:${session.projectId ?? "loose"}` : null);

// The mark to switch to, or null to leave the rail alone: it shows all, or was just picked.
export function railTarget(focus, session, pickedAt, now) {
  if (!session || focus === "all") return null;
  if (now - pickedAt < RAIL_HOLD_MS) return null;
  const target = session.projectId ?? "loose";
  return target === focus ? null : target;
}
