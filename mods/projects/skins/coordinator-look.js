// How a coordinator shows everywhere: its project's mark in an orange ring.
import { div } from "gpui-kit";
import { data } from "../store.js";
import { projectMark } from "./parts.js";

const RING = 1.5;

export function coordinatorProject(s) {
  const projects = data().projects;
  const index = projects.findIndex((p) => p.id === s?.coordinator);
  return index < 0 ? null : { project: projects[index], index };
}

// `size` is the ring's outer size; `ring` its colour, for marks drawn on an orange band. The dark
// fill keeps an orange project's letters readable there.
export function coordinatorMark(k, found, size, ring = k.coordinator) {
  const inner = size - 2 * (RING + 1);
  const radius = Math.round(size / 4);
  return div().size(size).flex_none().rounded(radius).bg(k.raw.darkest).border(RING).border_color(ring).flex().items_center().justify_center()
    .child(projectMark(k, found?.project, found?.index ?? 0, inner));
}
