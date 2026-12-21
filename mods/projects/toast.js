// Every notification, Herdr's own included, as the layout's "toast" mod. It looks like the
// shipped toast; in "Coordinators and my sessions" an agent's toast for a session a run
// started closes before it shows.
import { div, image } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { props, closeOverlay, run, theme } from "herdr";
import { shouldNotify } from "./notify-rule.js";

const DOT = { error: "blocked", warning: "working", success: "done", info: "accent" };
const LOGIN = /^([a-z0-9][a-z0-9_.-]{0,31}) needs login; run hc machine login \1$/;

// Props with an overlay and a title but no view are a notification.
export const isToastProps = (p) => Boolean(p?.overlay) && typeof p.title === "string" && !p.view;

export function initToast() {
  const p = props() ?? {};
  const terminal = p.action?.name === "agent.focus" ? p.action.args?.terminal : null;
  if (terminal && !shouldNotify(terminal)) closeOverlay(p.overlay);
}

export function renderToast(view) {
  const t = theme();
  const p = props() ?? {};
  const login = LOGIN.exec(p.body ?? "");
  const command = login ? `hc machine login ${login[1]}` : null;
  const text = (value) => p.fitHeight
    ? div().child(value)
    : div().truncate().child(typeof value === "string" ? value.split("\n", 1)[0] : value);
  return h_flex().id("toast")
    .when(p.fitHeight, (el) => el.w_full().min_h(70).flex_none().py(12))
    .when(!p.fitHeight, (el) => el.size_full())
    .px(18).gap(12).items_center().bg(t.popover).cursor_pointer().hover((s) => s.bg(t.hover))
    .on_click(() => {
      if (p.action?.name) run(p.action.name, p.action.args ?? {});
      closeOverlay(p.overlay);
    })
    .child(p.icon ? image(p.icon).w(18).h(18).flex_none() : div().size(8).rounded(4).flex_none().bg(t[DOT[p.level] ?? "accent"]))
    .child(v_flex().flex_1().overflow_hidden()
      .child(text(login ? `${login[1]} needs a login: run` : p.title ?? "").font_semibold().text_size(13).text_color(t.foreground))
      .when(!login && Boolean(p.body), (el) => el.child(text(p.body).text_size(12).text_color(t.muted)))
      .when(Boolean(login), (el) => el.child(loginRow(view, t, command))));
}

function loginRow(view, t, command) {
  return h_flex().gap(8).items_center()
    .child(div().flex_1().min_w(0).truncate().tooltip(command).text_size(12).text_color(t.muted).child(command))
    .child(div().id("toast-login-copy").flex_none().px(6).py(3).rounded(4).bg(t.raised)
      .text_size(12).text_color(t.foreground).cursor_pointer().hover((s) => s.bg(t.hover))
      .on_click((_e, cx) => { cx.stop_propagation(); cx.write_to_clipboard(command); view.copied = true; cx.notify(); })
      .child(view.copied ? "Copied" : "Copy"));
}
