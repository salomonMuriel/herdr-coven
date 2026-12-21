// The board by goal: what waits for the person, then each active goal with its open tasks,
// then open tasks under no goal. Cards come from the board skin (renderCard), so they
// behave as in the columns.
import { div } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { shared, setShared } from "herdr";
import { data } from "../store.js";
import { openDialog } from "../actions.js";
import { newTask } from "../board-drag.js";
import { GOAL_DIALOG } from "../overlay-sizes.js";
import { icon, tintedAction, stop } from "../controls.js";

const MODE_KEY = "projects.boardMode";
const CARD_WIDTH = 300;
const ORDER = { doing: 0, review: 1, todo: 2 };

export const boardMode = () => shared(MODE_KEY) ?? "goals";
export const setBoardMode = (mode) => setShared(MODE_KEY, mode);

const openGoal = (goal) => openDialog("goal", { goalId: goal.id }, GOAL_DIALOG);
const newGoal = (projectId) => openDialog("goal", { projectId }, GOAL_DIALOG);

function grid(k, tasks, renderCard, empty) {
  if (!tasks.length) return div().px(4).py(6).text_size(12).text_color(k.faint).child(empty);
  return h_flex().flex_wrap().gap(8).items_start()
    .children(tasks.map((t) => div().w(CARD_WIDTH).flex_none().child(renderCard(t))));
}

function sectionHead(k, id, title, count, color, { onTitle = null, actions = [] } = {}) {
  return h_flex().h(30).gap(8).items_center().flex_none()
    .child(div().w(3).h(16).rounded(1).bg(color))
    .child(div().id(`${id}-title`).text_size(14).font_weight(600).text_color(k.ink)
      .when(Boolean(onTitle), (el) => el.cursor_pointer().hover((s) => s.text_color(k.raw.purple)).on_mouse_down("left", stop).on_click(() => onTitle()))
      .child(title))
    .child(div().text_size(12).text_color(k.faint).child(count))
    .child(div().flex_1())
    .children(actions);
}

const byProgress = (a, b) => (ORDER[a.status] ?? 3) - (ORDER[b.status] ?? 3) || a.position - b.position;

function goalSection(k, ctx, goal, tasks, renderCard) {
  const open = tasks.filter((t) => t.status !== "done" && t.status !== "review").sort(byProgress);
  const done = tasks.filter((t) => t.status === "done").length;
  const count = `${open.length} open${done ? ` · ${done} done` : ""}`;
  return v_flex().gap(8)
    .child(sectionHead(k, `goal-${goal.id}`, goal.title, count, k.raw.purple, {
      onTitle: () => openGoal(goal),
      actions: [tintedAction(`goal-add-${goal.id}`, "Add task", k.raw.purple, () => newTask(ctx.group.project.id, "todo", ctx.filter, goal.id))],
    }))
    .child(grid(k, open, renderCard, "Nothing open under this goal"));
}

function doneGoals(k, goals) {
  if (!goals.length) return null;
  return h_flex().gap(8).flex_wrap().items_center()
    .child(icon("circle-check", 12, k.raw.green))
    .child(div().text_size(12).text_color(k.faint).child("Done lately:"))
    .children(goals.map((g) => div().id(`goal-done-${g.id}`).text_size(12).text_color(k.muted).cursor_pointer()
      .hover((s) => s.text_color(k.ink)).on_click(() => openGoal(g)).child(g.title)));
}

export function goalsBoard(view, k, ctx, renderCard) {
  const projectId = ctx.group.project.id;
  const tasks = Object.values(ctx.columns).flat();
  const goals = (data().goals ?? []).filter((g) => g.project_id === projectId);
  const active = goals.filter((g) => g.status === "active");
  const activeIds = new Set(active.map((g) => g.id));
  const review = tasks.filter((t) => t.status === "review");
  const loose = tasks.filter((t) => !activeIds.has(t.goal_id) && t.status !== "done" && t.status !== "review").sort(byProgress);
  const finished = doneGoals(k, goals.filter((g) => g.status === "done"));
  return v_flex().id("goals-board").flex_1().min_h(0).gap(20).overflow_y_scrollbar().pb(16)
    .when(review.length > 0, (el) => el.child(v_flex().gap(8)
      .child(sectionHead(k, "review", "Waiting for you", String(review.length), k.columns.review))
      .child(grid(k, review, renderCard, ""))))
    .children(active.map((g) => goalSection(k, ctx, g, tasks.filter((t) => t.goal_id === g.id), renderCard)))
    .child(v_flex().gap(8)
      .child(sectionHead(k, "loose", active.length ? "Not under a goal" : "Open work", String(loose.length), k.raw.comment, {
        actions: [tintedAction("goal-new", "New goal", k.raw.purple, () => newGoal(projectId))],
      }))
      .child(grid(k, loose, renderCard, "Nothing open")))
    .when(Boolean(finished), (el) => el.child(finished));
}
