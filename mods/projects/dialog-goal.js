// Create or edit a goal: one of the few outcomes a project works toward. Its tasks are filed
// under it from the task dialog or by the coordinator.
import { div } from "gpui-kit";
import { v_flex, h_flex, InputState, Input, TextareaState, Textarea } from "gpui-base";
import { props } from "herdr";
import { data, update, createGoal, removeRow } from "./store.js";
import { button, fieldLabel, fieldFrame, close, dialogHeader } from "./controls.js";

export function init(view) {
  const p = props();
  const goal = data().goals.find((g) => g.id === p.goalId) ?? null;
  view.goal = goal;
  view.projectId = goal?.project_id ?? p.projectId;
  view.title = InputState.new({ placeholder: "What this project is working toward", value: goal?.title ?? "" });
  view.notes = TextareaState.new({ placeholder: "Why it matters, what done looks like", value: goal?.notes ?? "", rows: 4 });
  view.notes.set_auto_grow(3, 8);
  view.focus = "title";
  for (const [name, input] of [["title", view.title], ["notes", view.notes]]) {
    input.on("focus", (_e, cx) => { view.focus = name; cx.notify(); });
    input.on("change", (_e, cx) => cx.notify());
  }
  view.title.on("submit", () => save(view));
  view.keepsFocus = true;
  view.title.focus();
}

function save(view, status = null) {
  const title = view.title.value().trim();
  if (!title) return;
  const notes = view.notes.value().trim();
  if (!view.goal) createGoal({ projectId: view.projectId, title, notes });
  else {
    const changes = Object.fromEntries(Object.entries({ title, notes, status: status ?? view.goal.status }).filter(([key, value]) => view.goal[key] !== value));
    if (Object.keys(changes).length) update("goals", view.goal.id, changes);
  }
  close();
}

const openCount = (goal) => data().tasks.filter((t) => t.goal_id === goal.id && t.status !== "done").length;

export function render(view, k) {
  const project = data().projects.find((p) => p.id === view.projectId);
  const goal = view.goal;
  return v_flex().id("goal-dialog").p(20).gap(0)
    .child(dialogHeader(k, goal ? "Goal" : `New goal in ${project?.name ?? "project"}`))
    .child(fieldLabel(k, "Title"))
    .child(fieldFrame(k, Input.new(view.title).h(36), view.focus === "title"))
    .child(fieldLabel(k, "Notes"))
    .child(fieldFrame(k, Textarea.new(view.notes).py(8), view.focus === "notes"))
    .when(Boolean(goal) && openCount(goal) > 0, (el) => el.child(div().pt(12).text_size(12.5).text_color(k.muted).child(`${openCount(goal)} open tasks under it`)))
    .child(h_flex().pt(24).gap(8).items_center()
      .when(Boolean(goal), (el) => el.child(button(k, "goal-delete", "Delete", "danger", () => { removeRow("goals", goal.id); close(); })))
      .child(div().flex_1())
      .child(button(k, "goal-cancel", "Cancel", "quiet", () => close()))
      .when(goal?.status === "active", (el) => el.child(button(k, "goal-done", "Mark done", "plain", () => save(view, "done"))))
      .when(goal?.status === "done", (el) => el.child(button(k, "goal-reopen", "Reopen", "plain", () => save(view, "active"))))
      .child(button(k, "goal-save", "Save", "primary", () => save(view))));
}
