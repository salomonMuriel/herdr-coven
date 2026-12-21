// The Overview, in the board's place: one row per project, the ones whose coordinator needs the
// person first, with its coordinator, its agents, its tasks and its active goals.
import { div } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { selectSession, showBoard, overviewJump } from "../actions.js";
import { needsYou } from "../needs-you.js";
import { data } from "../store.js";
import { overviewRows, STATES } from "../overview.js";
import { pill } from "../controls.js";
import { projectMark, needsYouPill, statusMark } from "./parts.js";
import { coordinatorMark } from "./coordinator-look.js";
import { waitingSection } from "./accept-parts.js";

const MARK = 30;
const CELL = 64;
const GOALS_SHOWN = 4;
const AGENT_CELLS = [["working", "Working"], ["blocked", "Blocked"], ["idle", "Idle"]];
const TASK_CELLS = [["review", "Review"], ["doing", "In progress"], ["todo", "To do"]];

function stateBadge(k, row) {
  if (row.state === "needs") return needsYouPill(k, STATES.needs);
  if (row.state === "working") return h_flex().gap(5).items_center().child(statusMark(k, "working")).child(div().text_size(11.5).text_color(k.muted).child("Working"));
  if (row.state === "idle") return pill(k.coordinator, "Idle");
  return div().text_size(11.5).text_color(k.faint).child("No coordinator");
}

function mark(k, row, index) {
  if (row.coordinator) return coordinatorMark(k, { project: row.project, index }, MARK + 4);
  return div().size(MARK + 4).flex_none().flex().items_center().justify_center().child(projectMark(k, row.project, index, MARK));
}

function messageLine(k, row) {
  if (row.question) return div().truncate().text_size(12.5).text_color(k.ink).child(row.question);
  if (row.note) return div().truncate().text_size(12.5).text_color(k.muted).child(row.note);
  return null;
}

function goalChip(k, goal) {
  const counts = `${goal.open} open${goal.done ? ` · ${goal.done} done` : ""}`;
  return h_flex().max_w(260).h(20).px(7).gap(6).items_center().rounded(4).bg(k.raw.background).text_size(11.5)
    .child(div().min_w(0).truncate().text_color(k.ink).child(goal.title))
    .child(div().flex_none().text_color(k.faint).child(counts));
}

function goalsLine(k, goals) {
  if (!goals.length) return null;
  const more = goals.length - GOALS_SHOWN;
  return h_flex().flex_wrap().gap(6).items_center()
    .children(goals.slice(0, GOALS_SHOWN).map((g) => goalChip(k, g)))
    .when(more > 0, (el) => el.child(div().text_size(11.5).text_color(k.faint).child(`+${more}`)));
}

function cell(k, value, color) {
  return div().w(CELL).flex_none().text_center().text_size(14).font_weight(600).text_color(value ? color : k.dim).child(String(value));
}

function cells(k, counts, keys, colors) {
  return h_flex().flex_none().children(keys.map(([key]) => cell(k, counts[key], colors[key])));
}

function row(k, model, r) {
  const id = `ov-${r.project.id}`;
  const index = model.groups.indexOf(r.group);
  const message = messageLine(k, r);
  const goals = goalsLine(k, r.goals);
  const open = () => (r.coordinator ? selectSession(r.coordinator) : showBoard(r.project.id));
  return h_flex().id(id).flex_none().px(12).py(10).gap(12).items_start().rounded(8).bg(k.raw.darker).cursor_pointer()
    .border_1().border_color(r.state === "needs" ? k.coordinator : k.line)
    .hover((s) => s.bg(k.hover))
    .tooltip(r.coordinator ? "Open the coordinator" : "Open the board")
    .on_click(() => open())
    .child(mark(k, r, index))
    .child(v_flex().flex_1().min_w(0).gap(5)
      .child(h_flex().gap(10).items_center().min_w(0)
        .child(div().truncate().text_size(14).font_weight(600).text_color(r.coordinator ? k.coordinator : k.ink).child(r.project.name))
        .child(stateBadge(k, r)))
      .when(Boolean(message), (el) => el.child(message))
      .when(Boolean(goals), (el) => el.child(goals)))
    .child(h_flex().flex_none().pt(6).gap(16)
      .child(cells(k, r.agents, AGENT_CELLS, k.status))
      .child(cells(k, r.tasks, TASK_CELLS, k.columns)));
}

function columnLabels(k, title, keys) {
  return v_flex().flex_none().gap(2)
    .child(div().text_size(11).font_weight(600).text_color(k.muted).text_center().child(title))
    .child(h_flex().children(keys.map(([, label]) => div().w(CELL).flex_none().text_center().text_size(11).text_color(k.faint).child(label))));
}

function header(k, rows) {
  const needing = rows.filter((r) => r.state === "needs").length;
  const working = rows.reduce((n, r) => n + r.agents.working, 0);
  const summary = [needing ? `${needing} need you` : "Nothing needs you", `${working} agent${working === 1 ? "" : "s"} working`].join(" · ");
  return h_flex().h(40).flex_none().gap(14).items_center()
    .child(div().px(6).text_size(18).font_weight(600).child("Overview"))
    .child(div().text_size(12.5).text_color(k.faint).child(summary));
}

function projectsHead(k) {
  return h_flex().flex_none().pt(14).gap(14).items_end()
    .child(div().flex_1().px(6).text_size(13).font_weight(600).child("Projects"))
    .child(h_flex().flex_none().pr(12).gap(16)
      .child(columnLabels(k, "Agents", AGENT_CELLS))
      .child(columnLabels(k, "Tasks", TASK_CELLS)));
}

// The sidebar's To accept count asks for Waiting for you, the first child, to be in view.
function followJump(view) {
  if (!view.overviewScroll || view.overviewJump === overviewJump()) return;
  view.overviewJump = overviewJump();
  view.overviewScroll.scroll_to_item(0);
}

export function overview(view, model, k) {
  const db = data();
  const needing = new Set(needsYou(model.sessions).map((s) => s.id));
  const rows = overviewRows(model.groups, { goals: db.goals, coordinators: db.coordinators, needing });
  followJump(view);
  return v_flex().size_full().min_h(0).p(16).gap(12).bg(k.raw.background).font_family(k.font).text_color(k.ink)
    .child(header(k, rows))
    .child(v_flex().id("overview-rows").flex_1().min_h(0).gap(8).overflow_y_scrollbar()
      .when(Boolean(view.overviewScroll), (el) => el.track_scroll(view.overviewScroll))
      .child(waitingSection(k, model))
      .child(projectsHead(k))
      .when(rows.length === 0, (el) => el.child(div().px(6).text_size(13).text_color(k.faint).child("No projects yet")))
      .children(rows.map((r) => row(k, model, r))));
}
