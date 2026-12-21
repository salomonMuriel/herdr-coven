// The Overview's first section, Waiting for you: every task in Review across projects, with its
// worker's summary, Accept and Send back.
import { div } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { openDialog } from "../actions.js";
import { openTask } from "../board-drag.js";
import { tintedAction } from "../controls.js";
import { waitingForYou, firstLine } from "../accept-list.js";
import { answerState, queueAnswer } from "../answers.js";
import { SEND_BACK_DIALOG } from "../overlay-sizes.js";
import { projectMark } from "./parts.js";

const MARK = 22;

function answerLine(k, task) {
  const answer = answerState(task);
  if (answer?.state === "sending") return div().flex_none().text_size(11.5).text_color(k.faint).child("Sending…");
  if (answer?.state === "sent") return div().flex_none().max_w(220).truncate().text_size(11.5).text_color(k.muted).child(answer.text);
  return null;
}

function actions(k, task) {
  return answerLine(k, task) ?? h_flex().flex_none().gap(6)
    .child(tintedAction(`wait-accept-${task.id}`, "Accept", k.raw.green, () => queueAnswer(task, "accept")))
    .child(tintedAction(`wait-back-${task.id}`, "Send back", k.columns.review, () => openDialog("send-back", { taskId: task.id }, SEND_BACK_DIALOG)));
}

function item(k, model, { task, group }) {
  const summary = firstLine(task.report);
  return h_flex().id(`wait-${task.id}`).flex_none().px(12).py(8).gap(10).items_center().rounded(8).bg(k.raw.darker).cursor_pointer()
    .border_1().border_color(k.line)
    .hover((s) => s.bg(k.hover))
    .tooltip("Open the card")
    .on_click(() => openTask(task))
    .child(projectMark(k, group.project, model.groups.indexOf(group), MARK))
    .child(v_flex().flex_1().min_w(0).gap(2)
      .child(h_flex().gap(8).items_center().min_w(0)
        .child(div().flex_none().max_w(160).truncate().text_size(12).font_weight(600).text_color(k.muted).child(group.project.name))
        .child(div().min_w(0).truncate().text_size(13.5).font_weight(600).text_color(k.ink).child(task.title)))
      .when(Boolean(summary), (el) => el.child(div().truncate().text_size(12.5).text_color(k.muted).child(summary))))
    .child(actions(k, task));
}

export function waitingSection(k, model) {
  const waiting = waitingForYou(model.groups);
  return v_flex().id("waiting").flex_none().gap(6)
    .child(h_flex().px(6).gap(8).items_center()
      .child(div().text_size(13).font_weight(600).child("Waiting for you"))
      .when(waiting.length > 0, (el) => el.child(div().text_size(12.5).font_weight(600).text_color(k.columns.review).child(String(waiting.length)))))
    .when(waiting.length === 0, (el) => el.child(div().px(6).text_size(12.5).text_color(k.faint).child("Nothing to accept")))
    .children(waiting.map((w) => item(k, model, w)));
}
