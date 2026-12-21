// The Projects tab's rows, as the Herdr window's Overview draws them: each project's coordinator,
// its agents, its tasks and its active goals. A row opens the coordinator, else the project.
import { h, link, agentPath } from "./dom.js";
import { projectMark, coordinatorMark } from "./tree.js";

const STATE = {
  needs: { text: "Needs you", tone: "need" },
  working: { text: "Working", tone: "work" },
  idle: { text: "Idle", tone: "calm" },
  none: { text: "No coordinator", tone: "calm" },
};
const AGENTS = [["working", "working"], ["blocked", "blocked"], ["idle", "idle"]];
const TASKS = [["review", "review"], ["doing", "in progress"], ["todo", "to do"]];

function counts(title, values, keys) {
  return h("div", { class: "glance-counts" }, h("span", { class: "muted", text: title }),
    keys.map(([key, label]) => h("span", { class: values[key] ? `n ${key}` : "n zero" }, h("b", { text: String(values[key]) }), ` ${label}`)));
}

function goalChip(goal) {
  return h("span", { class: "goal" }, h("span", { class: "goal-title", text: goal.title }),
    h("span", { class: "muted", text: `${goal.open} open${goal.done ? ` · ${goal.done} done` : ""}` }));
}

export function glanceRow(project, row) {
  const agent = project.coordinator?.agent;
  const state = STATE[row.state] ?? STATE.none;
  const message = row.question ?? row.note;
  return link(agent ? agentPath(agent) : `/projects/${project.id}`, { class: `glance${row.state === "needs" ? " needs" : ""}` },
    h("div", { class: "glance-head" },
      agent ? coordinatorMark(project) : projectMark(project),
      h("strong", { class: agent ? "coordinated" : null, text: project.name }),
      h("span", { class: `chip ${state.tone}`, text: state.text })),
    message ? h("p", { class: row.question ? "glance-msg ask" : "glance-msg muted", text: message }) : null,
    counts("Agents", row.agents, AGENTS),
    counts("Tasks", row.tasks, TASKS),
    row.goals.length ? h("div", { class: "glance-goals" }, row.goals.map(goalChip)) : null);
}
