// The Herdr sidebar's shape: a project, its coordinator pinned on top, then each repo with
// the agents working in it, then the project's agents outside any repo.
import { h, link, agentPath, statusOf, chip, ago } from "./dom.js";

const FOLDER = '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/></svg>';

// Mirrors projectColor in mods/projects/skins/tokens.js.
const PROJECT_COLORS = ["#8be9fd", "#50fa7b", "#ffb86c", "#ff79c6", "#bd93f9", "#f1fa8c"];

function projectColor(project) {
  const stored = Number.parseInt(project.color, 10);
  const slot = Number.isFinite(stored) ? stored : [...project.id].reduce((sum, char) => sum + char.charCodeAt(0), 0);
  return PROJECT_COLORS[slot % PROJECT_COLORS.length];
}

// The project's logo, emoji or letters when it has them, else its colour.
export function projectMark(project) {
  const icon = project.icon ?? "";
  if (icon.startsWith("image:")) {
    const version = encodeURIComponent(icon.split(":")[1] ?? "");
    return h("img", { class: "mark-image", alt: "", src: `/api/projects/${encodeURIComponent(project.id)}/icon?v=${version}` });
  }
  return icon ? h("span", { class: "mark-text", text: icon }) : h("i", { class: "mark", style: `background:${projectColor(project)}` });
}

// A coordinator's mark: the project's own in an orange ring, as in the Herdr window.
export const coordinatorMark = (project) => h("span", { class: "coordinator-ring" }, projectMark(project));

function icon(markup) {
  const span = h("span", { class: "tree-icon" });
  span.innerHTML = markup;
  return span;
}

// A dot in the status's colour; a chip only when the agent waits on the person.
export function sessionRow(agent, title = null, depth = 0) {
  const state = statusOf(agent);
  const loud = state.tone === "need" || state.tone === "wait";
  return link(agentPath(agent), { class: `tree-row depth-${depth} tone-${state.tone}` },
    h("i", { class: `dot ${state.tone}`, title: state.text }),
    h("div", { class: "row-main" },
      h("strong", { text: title ?? (agent.task_title || agent.title) }),
      h("span", { class: "muted", text: agent.msg || `${agent.machine}/${agent.address}` })),
    h("div", { class: "row-side" }, loud ? chip(state) : null, h("span", { class: "muted small", text: ago(agent.status_ms) })));
}

function repoRow(repo, count) {
  return h("div", { class: "tree-repo" }, icon(FOLDER), h("span", { text: repo.name }), h("span", { class: "muted small", text: String(count) }));
}

function counts(project) {
  const needs = project.agents.filter((a) => a.need).length;
  const review = project.tasks.filter((t) => t.status === "review").length;
  return [
    needs ? h("span", { class: "chip need", text: `${needs} need you` }) : null,
    review ? h("span", { class: "chip wait", text: `${review} to review` }) : null,
  ];
}

export function projectHead(project) {
  return link(`/projects/${project.id}`, { class: "tree-project" },
    projectMark(project),
    h("strong", { text: project.name }),
    h("span", { class: "muted small", text: `${project.agents.length}` }),
    h("span", { class: "spacer" }),
    ...counts(project),
    h("span", { class: "chevron", text: "›" }));
}

// The coordinator first, then each repo's agents, then agents in no repo.
export function projectSessions(project, { withCoordinator = true } = {}) {
  const coordinator = project.coordinator?.agent;
  const rest = project.agents.filter((a) => a !== coordinator && a.id !== coordinator?.id);
  const rows = withCoordinator && coordinator ? [sessionRow(coordinator, "Coordinator")] : [];
  const flat = project.repos.length <= 1;
  for (const repo of project.repos) {
    const agents = rest.filter((a) => a.repo_id === repo.id);
    if (!agents.length) continue;
    if (!flat) rows.push(repoRow(repo, agents.length));
    rows.push(...agents.map((a) => sessionRow(a, null, flat ? 0 : 1)));
  }
  const known = new Set(project.repos.map((r) => r.id));
  rows.push(...rest.filter((a) => !known.has(a.repo_id)).map((a) => sessionRow(a)));
  return rows;
}

export function looseBlock(agents) {
  return h("section", { class: "tree" },
    h("div", { class: "tree-project static" }, h("i", { class: "mark", style: "background:var(--line)" }), h("strong", { text: "Not in a project" }),
      h("span", { class: "muted small", text: String(agents.length) })),
    h("div", { class: "tree-body" }, agents.map((a) => sessionRow(a))));
}
