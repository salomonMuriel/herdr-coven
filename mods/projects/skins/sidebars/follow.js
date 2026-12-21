// The sidebar follows the conversation on screen: its project's mark, its project unfolded, its row in view.
import { setShared, shared } from "herdr";
import { followKey, railTarget } from "../../follow-rule.js";

let pickedAt = 0;
export const notePick = () => { pickedAt = Date.now(); };

export function storedFocus(model) {
  const stored = shared("projects.focus") ?? "all";
  return stored === "loose" || model.groups.some((g) => g.project.id === stored) ? stored : "all";
}

// Runs before the sidebar is drawn, so the switch and the unfold land in the same frame.
// Returns the mark to show.
export function follow(view, model) {
  const focus = storedFocus(model);
  const session = model.sessions.find((s) => s.active) ?? null;
  const key = followKey(session);
  if (key === view.followed) return focus;
  view.followed = key;
  if (session?.projectId) view.unfold(session.projectId);
  const target = railTarget(focus, session, pickedAt, Date.now());
  if (!target) return focus;
  setShared("projects.focus", target);
  return target;
}

// Scrolls the active row into view once per session and panel, so the person's own scrolling isn't undone.
export function reveal(view, handle, panel, index) {
  const key = `${view.followed}:${panel}`;
  if (key === view.revealed) return;
  view.revealed = key;
  if (index >= 0) handle.scroll_to_item(index);
}
