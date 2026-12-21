// Send a task in Review back with a note: to the project's coordinator, else its agent.
import { div } from "gpui-kit";
import { v_flex, h_flex, TextareaState, Textarea } from "gpui-base";
import { props } from "herdr";
import { data } from "./store.js";
import { button, fieldLabel, fieldFrame, close, dialogHeader } from "./controls.js";
import { queueAnswer } from "./answers.js";

export function init(view) {
  view.task = data().tasks.find((t) => t.id === props().taskId) ?? null;
  view.note = TextareaState.new({ placeholder: "What to change", value: "", rows: 5 });
  view.note.set_auto_grow(4, 10);
  view.note.on("change", (_e, cx) => cx.notify());
  view.keepsFocus = true;
  view.note.focus();
}

function send(view) {
  const note = view.note.value().trim();
  if (!note || !view.task) return;
  queueAnswer(view.task, "send-back", note);
  close();
}

export function render(view, k) {
  const task = view.task;
  const ready = Boolean(task) && view.note.value().trim().length > 0;
  return v_flex().id("send-back-dialog").p(20)
    .child(dialogHeader(k, "Send back"))
    .child(div().pt(6).truncate().text_size(12.5).text_color(k.muted).child(task?.title ?? "The task is gone"))
    .child(fieldLabel(k, "Note"))
    .child(fieldFrame(k, Textarea.new(view.note).py(8), true))
    .child(h_flex().pt(20).gap(8).items_center()
      .child(div().flex_1())
      .child(button(k, "send-back-cancel", "Cancel", "quiet", () => close()))
      .child(button(k, "send-back-send", "Send back", ready ? "primary" : "plain", () => send(view))));
}
