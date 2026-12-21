// The task dialog's Delete: a task with open sessions first says which close and which agents stop.
import { div } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { button, close } from "./controls.js";
import { machineLabel } from "./machines.js";
import { data } from "./store.js";
import { openSessions, deleteTask, isBusy } from "./delete-task.js";

const AGENT_LABEL = { working: "agent working", blocked: "agent blocked" };

// An agent may have started on the task since the dialog opened.
const currentTask = (view) => data().tasks.find((t) => t.id === view.task.id) ?? view.task;

function askDelete(view, cx) {
  const sessions = openSessions(currentTask(view));
  if (sessions.length === 0) {
    deleteTask(currentTask(view));
    close();
    return;
  }
  view.deleting = sessions;
  cx.notify();
}

function sessionLine(k, session) {
  return h_flex().gap(8).items_center().text_size(13)
    .child(div().text_color(k.ink).child(`${session.repo} on ${machineLabel(session.machine)}`))
    .when(isBusy(session), (el) => el.child(div().text_color(k.danger).child(AGENT_LABEL[session.agent])));
}

export function deleteWarning(view, k) {
  return v_flex().mt(24).p(12).gap(6).rounded(k.radius).bg(k.panel)
    .child(div().text_size(13).font_weight(600).text_color(k.ink).child(`Delete ${view.task.title}? Its open sessions close:`))
    .children(view.deleting.map((session) => sessionLine(k, session)));
}

export function deleteButtons(view, k) {
  const cancel = (cx) => { view.deleting = null; cx.notify(); };
  const confirm = () => { deleteTask(currentTask(view)); close(); };
  return h_flex().pt(12).gap(8).items_center()
    .child(div().flex_1())
    .child(button(k, "task-delete-cancel", "Cancel", "quiet", cancel))
    .child(button(k, "task-delete-confirm", "Close sessions and delete", "danger", confirm));
}

export const deleteButton = (view, k) => button(k, "task-delete", "Delete", "danger", (cx) => askDelete(view, cx));
