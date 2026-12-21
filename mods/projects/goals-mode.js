// Whether a project's board draws Goals or Columns: the person's last choice.
import { shared, setShared } from "herdr";

const VIEW_KEY = "projects.goalsMode";
// actions.js keeps project/today/overview under this key; older windows may hold goals/columns there.
const OLD_KEY = "projects.boardMode";
const MODES = ["goals", "columns"];

export const boardMode = () => shared(VIEW_KEY) ?? "goals";
export const setBoardMode = (mode) => setShared(VIEW_KEY, mode);

export function adoptOldBoardMode() {
  const old = shared(OLD_KEY);
  if (!MODES.includes(old)) return;
  if (!shared(VIEW_KEY)) setBoardMode(old);
  setShared(OLD_KEY, "project");
}
