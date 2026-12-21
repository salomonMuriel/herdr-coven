// The page: polls the overview and renders the view the address names. Views: Needs you (/),
// Projects (/projects, and /agents for older links), one project (/projects/<id>) and one agent
// (/agents/<machine>/<address>).
import { api } from "./api.js";
import { h, isTyping } from "./dom.js";
import { renderNeeds } from "./needs.js";
import { renderProjects, renderProject } from "./projects.js";
import { renderChat, leaveChat } from "./chat.js";

const POLL_MS = 4000;
const view = document.getElementById("view");
let overview = null;
let renderedPath = null;

function route() {
  const path = location.pathname;
  const agent = path.match(/^\/agents\/([^/]+)\/([^/]+)$/);
  if (agent) return { name: "agent", id: `${decodeURIComponent(agent[1])}/${decodeURIComponent(agent[2])}` };
  const project = path.match(/^\/projects\/([^/]+)$/);
  if (project) return { name: "project", id: decodeURIComponent(project[1]) };
  if (path === "/projects" || path === "/agents") return { name: "projects" };
  return { name: "needs" };
}

function findAgent(id) {
  for (const project of overview.projects) {
    const agent = project.agents.find((a) => a.id === id);
    if (agent) return { agent, back: { path: `/projects/${project.id}`, label: project.name } };
  }
  const agent = overview.other.find((a) => a.id === id);
  return { agent, back: { path: "/projects", label: "Projects" } };
}

function renderMachines(machines) {
  document.getElementById("machines").replaceChildren(...Object.entries(machines ?? {}).map(([name, machine]) =>
    h("span", { class: machine.connected ? "up" : "down", title: machine.error || "connected" }, h("i", { class: "dot" }), name)));
}

function renderTabs(current) {
  const needs = overview.projects.reduce((n, p) => n + p.agents.filter((a) => a.need).length + p.tasks.filter((t) => t.status === "review").length, 0)
    + overview.other.filter((a) => a.need).length;
  document.querySelectorAll(".tabs a").forEach((tab) => tab.classList.toggle("on", tab.dataset.view === current || (tab.dataset.view === "projects" && (current === "project" || current === "agent"))));
  document.getElementById("need-count").textContent = needs ? String(needs) : "";
  document.title = needs ? `(${needs}) Herdr` : "Herdr";
}

function render(force = false) {
  if (!overview) return;
  const current = route();
  const moved = renderedPath !== location.pathname;
  renderTabs(current.name);
  document.body.classList.toggle("in-chat", current.name === "agent");
  if (current.name === "agent") {
    const { agent, back } = findAgent(current.id);
    renderChat(view, agent, back);
  } else {
    leaveChat();
    if (!moved && !force && isTyping(view)) return;
    // Specs arrive after the view; showing them waits while the person types.
    const refresh = () => render();
    if (current.name === "needs") renderNeeds(view, overview, refresh);
    if (current.name === "projects") renderProjects(view, overview);
    if (current.name === "project") renderProject(view, overview, current.id, refresh);
  }
  if (moved) window.scrollTo(0, 0);
  renderedPath = location.pathname;
}

async function poll() {
  try {
    overview = await api("/api/overview");
    renderMachines(overview.machines);
    render();
  } catch (error) {
    document.getElementById("machines").textContent = error.message;
  }
}

document.querySelectorAll(".tabs a").forEach((tab) => tab.addEventListener("click", (event) => {
  event.preventDefault();
  history.pushState({}, "", tab.getAttribute("href"));
  render(true);
}));
window.addEventListener("route", () => render(true));
window.addEventListener("popstate", () => render(true));
poll();
setInterval(() => {
  if (document.visibilityState === "visible") poll();
}, POLL_MS);
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible") poll();
});
