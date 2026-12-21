// Projects: a row per project (glance.js), and one project's page (its coordinator, finished
// work, specs, goals with their tasks, sessions by repo and a task form).
import { api, showResult } from "./api.js";
import { h, link, agentPath, statusOf, chip, fill } from "./dom.js";
import { reviewCard, specCard, specsOf, section } from "./needs.js";
import { projectSessions, looseBlock } from "./tree.js";
import { glanceRow } from "./glance.js";

const STATUS_TEXT = { todo: "To do", doing: "In progress", review: "In review" };

// One row per project, those whose coordinator needs the person first, then agents in no project.
export function renderProjects(container, overview) {
  const byId = new Map(overview.projects.map((p) => [p.id, p]));
  const rows = (overview.rows ?? []).filter((row) => byId.has(row.project_id));
  fill(container,
    rows.length ? h("div", { class: "glances" }, rows.map((row) => glanceRow(byId.get(row.project_id), row))) : h("p", { class: "empty big", text: "No projects yet" }),
    overview.other.length ? looseBlock(overview.other) : null);
}

function taskRow(task, agentsByTask) {
  const agent = agentsByTask.get(task.id);
  const main = h("div", { class: "row-main" },
    h("strong", { text: task.title }),
    h("span", { class: "muted", text: (task.report || "").split("\n")[0] || STATUS_TEXT[task.status] || "" }));
  if (agent) return link(agentPath(agent), { class: "row-link" }, main, h("div", { class: "row-side" }, chip(statusOf(agent))));
  return h("div", { class: "row-link static" }, main, h("div", { class: "row-side" }, h("span", { class: "chip calm", text: STATUS_TEXT[task.status] ?? task.status })));
}

function coordinatorBlock(project) {
  const coordinator = project.coordinator;
  if (!coordinator?.agent) {
    return h("div", { class: "card quiet" }, h("strong", { text: "Coordinator" }),
      h("p", { class: "muted", text: "Not running. Start it from the Herdr window (Coordinator on the project's row)." }));
  }
  const agent = coordinator.agent;
  return link(agentPath(agent), { class: "card coordinator" },
    h("div", { class: "card-head" }, h("strong", { text: "Coordinator" }), chip(statusOf(agent))),
    h("p", { class: agent.need ? "ask" : "muted", text: agent.msg || coordinator.note || "Open the conversation" }));
}

function taskForm(project) {
  const title = h("input", { placeholder: "Title", required: true, maxlength: "300" });
  const repos = project.repos ?? [];
  const repo = h("select", { "aria-label": "Repo" }, repos.length !== 1 ? h("option", { value: "", text: "Whole project" }) : null,
    repos.map((r) => h("option", { value: r.id, text: r.name })));
  const notes = h("textarea", { rows: "3", placeholder: "Notes" });
  const result = h("span", { class: "result", "aria-live": "polite" });
  const send = async (event) => {
    event.preventDefault();
    try {
      const task = await api("/api/tasks", { project_id: project.id, subproject_id: repo.value || null, title: title.value.trim(), notes: notes.value.trim() });
      title.value = "";
      notes.value = "";
      showResult(result, `Added ${task.title}`);
    } catch (error) {
      showResult(result, error.message, true);
    }
  };
  return h("details", { class: "card quiet" }, h("summary", { text: "Add a task" }),
    h("form", { class: "stack", onsubmit: send }, title, repos.length ? repo : null, notes, h("div", { class: "actions" }, h("button", { type: "submit", class: "primary", text: "Add to To do" }), result)));
}

export function renderProject(container, overview, projectId, refresh) {
  const project = overview.projects.find((p) => p.id === projectId);
  if (!project) {
    fill(container, h("p", { class: "empty", text: "No such project" }), link("/projects", { class: "back" }, "‹ Projects"));
    return;
  }
  const agentsByTask = new Map(project.agents.filter((a) => a.task_id).map((a) => [a.task_id, a]));
  const review = project.tasks.filter((t) => t.status === "review");
  const open = project.tasks.filter((t) => t.status !== "review");
  const goalIds = new Set(project.goals.map((g) => g.id));
  const loose = open.filter((t) => !goalIds.has(t.goal_id));
  const specs = specsOf(project, refresh);
  const sessions = projectSessions(project, { withCoordinator: false });
  fill(container, 
    h("header", { class: "page-head" }, link("/projects", { class: "back" }, "‹ Projects"), h("h1", { text: project.name })),
    coordinatorBlock(project),
    review.length ? section("Finished work", review.length, h("div", { class: "cards" }, review.map((t) => reviewCard(t, project.name)))) : null,
    specs.length ? section("Specs", specs.length, h("div", { class: "cards" }, specs.map((s) => specCard(s, project)))) : null,
    ...project.goals.map((goal) => {
      const tasks = open.filter((t) => t.goal_id === goal.id);
      return section(goal.title, tasks.length, tasks.length ? h("div", { class: "rows" }, tasks.map((t) => taskRow(t, agentsByTask))) : h("p", { class: "muted", text: "Nothing open" }));
    }),
    loose.length ? section(project.goals.length ? "Not under a goal" : "Open work", loose.length, h("div", { class: "rows" }, loose.map((t) => taskRow(t, agentsByTask)))) : null,
    sessions.length ? section("Sessions", null, h("div", { class: "tree-body" }, sessions)) : null,
    taskForm(project),
  );
}
