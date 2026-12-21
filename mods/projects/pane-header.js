// Each pane's header (the layout's pane frame names this mod). A coordinator's pane gets an
// orange band with its project's logo; every other pane gets Herdr's own `pane` header.
import { div, svg, image } from "gpui-kit";
import { h_flex } from "gpui-base";
import { panes, props, run, theme, home, layout } from "herdr";
import { data } from "./store.js";
import { canonical } from "./machines.js";
import { COORDINATOR_TITLE } from "./coordinator-labels.js";
import { coordinatorMark } from "./skins/coordinator-look.js";
import { TOKENS } from "./skins/tokens.js";

// The first visible tab frame, including the active child of a stack.
function paneFrame(node) {
  if (!node || node.hidden) return null;
  if (node.content?.tab && node.content.pane) return node.content.pane;
  let children = node.children ?? [];
  if (node.type === "stack") {
    const visible = children.filter((child) => !child.hidden);
    children = [visible.find((child) => child.id === node.active) ?? visible[0]];
  }
  for (const child of children) {
    const frame = paneFrame(child);
    if (frame) return frame;
  }
  return null;
}

function programIcon(program, size, color) {
  if (!program?.icon) return null;
  return program.tint ? svg(program.icon).size(size).flex_none().text_color(color) : image(program.icon).w(size).h(size).flex_none();
}

function folder(cwd) {
  if (!cwd) return "";
  const h = home();
  return cwd === h ? "~" : cwd.startsWith(`${h}/`) ? `~${cwd.slice(h.length)}` : cwd;
}

function paneProject(pane) {
  const tab = canonical(pane.tab);
  const db = data();
  const row = (db.coordinators ?? []).find((c) => c.tab === tab);
  const index = row ? db.projects.findIndex((p) => p.id === row.project_id) : -1;
  return index < 0 ? null : { project: db.projects[index], index };
}

function button(colors, id, name, command, args) {
  return div().id(id).p(3).rounded(4).text_color(colors.dim)
    .hover((s) => s.bg(colors.hover).text_color(colors.ink))
    .on_click((_e, cx) => { cx.stop_propagation(); run(command, args); })
    .child(svg(`mods/pane/${name}.svg`).size(14));
}

function buttons(colors, pane) {
  const id = pane.pane;
  return [
    button(colors, `ph-r-${id}`, "split-right", "pane.split", { direction: "right", pane: id }),
    button(colors, `ph-d-${id}`, "split-down", "pane.split", { direction: "down", pane: id }),
    button(colors, `ph-z-${id}`, pane.zoomed ? "unzoom" : "zoom", "pane.zoom", { pane: id }),
    button(colors, `ph-x-${id}`, "close", "pane.close", { pane: id }),
  ];
}

function status(colors, state) {
  if (state === "working") return svg("mods/workspace-chrome/spinner.svg").size(12).flex_none().text_color(colors.working).spin(900);
  if (state === "blocked") return div().flex_none().px(6).h(18).flex().items_center().rounded(5).bg(colors.blockedBg)
    .text_size(10.5).font_semibold().text_color(colors.blocked).child("Needs you");
  if (state === "done") return div().size(7).flex_none().rounded(4).bg(colors.done);
  return null;
}

function frame(view, pane, colors) {
  const bottom = paneFrame(layout())?.header?.position === "bottom";
  return h_flex().id(`pane-head-${pane.pane}`).size_full().px(10).gap(8).items_center()
    .bg(colors.bg)
    .when(bottom, (el) => el.border_t(1))
    .when(!bottom, (el) => el.border_b(1))
    .border_color(colors.line)
    .text_size(12)
    .on_hover((hovered, cx) => { view.hovered = hovered ? "pane" : null; cx.notify(); })
    .on_click(() => run("pane.focus", { pane: pane.pane }));
}

function plainHeader(view, pane) {
  const t = theme();
  const colors = { bg: t.background, line: t.border, ink: t.foreground, dim: t.dim, hover: t.hover,
    working: t.working, blocked: t.blocked, blockedBg: `${t.blocked}26`, done: t.done };
  const name = pane.name || ((pane.program?.agent || pane.program?.shell) && pane.program.name) || pane.title || pane.program?.name || "shell";
  const pic = programIcon(pane.program, 14, t.dim);
  const mark = status(colors, pane.status);
  return frame(view, pane, colors)
    .when(Boolean(pic), (el) => el.child(pic))
    .child(div().flex_none().truncate().max_w(260).font_medium().text_color(t.foreground).child(name))
    .child(div().flex_1().truncate().text_color(t.dim).child(folder(pane.cwd)))
    .when(Boolean(mark), (el) => el.child(mark))
    .when(view.hovered === "pane", (el) => el.children(buttons(colors, pane)));
}

// Dark ink on the orange band; the status keeps its meaning through shape, not colour.
function coordinatorHeader(view, pane, found) {
  const k = TOKENS;
  const ink = k.raw.darkest;
  const colors = { bg: k.coordinator, line: k.coordinator, ink, dim: `${ink}b3`, hover: `${ink}26`,
    working: ink, blocked: k.coordinator, blockedBg: ink, done: ink };
  const mark = status(colors, pane.status);
  return frame(view, pane, colors).font_family(k.font)
    .child(coordinatorMark(k, found, 20, ink))
    .child(div().flex_1().min_w(0).truncate().font_weight(700).text_color(ink).child(`${COORDINATOR_TITLE} \u00b7 ${found.project.name}`))
    .when(Boolean(mark), (el) => el.child(mark))
    .when(view.hovered === "pane", (el) => el.children(buttons(colors, pane)));
}

export function paneHeader(view) {
  const pane = panes().find((p) => p.pane === props()?.pane);
  if (!pane) return div();
  // Only the coordinator's own agent pane: a shell split beside it keeps the plain header.
  const found = pane.terminal && pane.program?.agent ? paneProject(pane) : null;
  return found ? coordinatorHeader(view, pane, found) : plainHeader(view, pane);
}
