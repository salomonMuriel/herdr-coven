// What needs the person, across projects: agents waiting or asking, finished work to accept
// or send back, and draft specs to approve. Its rows and cards are reused on project pages.
import { api, showResult } from "./api.js";
import { h, fill } from "./dom.js";
import { markdown } from "./markdown.js";
import { sessionRow, projectHead } from "./tree.js";

const SPECS_FRESH_MS = 60000;
const specCache = new Map();
// Cards are rebuilt on each poll, so what the person opened stays open by key.
const opened = new Set();

function remembered(element, key, attribute = "open") {
  if (opened.has(key)) element[attribute] = true;
  return element;
}

async function act(button, result, path, body) {
  button.disabled = true;
  try {
    const answer = await api(path, body ?? {});
    showResult(result, answer.result || "Done");
    return true;
  } catch (error) {
    showResult(result, error.message, true);
    button.disabled = false;
    return false;
  }
}

function noteForm(placeholder, label, submit) {
  const input = h("textarea", { rows: "2", placeholder });
  const button = h("button", { type: "submit", text: label });
  const form = h("form", { class: "reply", hidden: true, onsubmit: async (event) => {
    event.preventDefault();
    if (!input.value.trim()) return;
    if (await submit(input.value.trim(), button)) input.value = "";
  } }, input, button);
  return { form, input };
}

export function reviewCard(task, projectName) {
  const result = h("span", { class: "result", "aria-live": "polite" });
  const back = noteForm("What needs to change", "Send back", (note, button) => act(button, result, `/api/tasks/${task.id}/send-back`, { note }));
  const long = (task.report || "").length > 280;
  const report = h("div", { class: long && !opened.has(`all-${task.id}`) ? "prose clamp" : "prose" });
  report.innerHTML = markdown(task.report || "No summary yet");
  const accept = h("button", { type: "button", class: "primary", text: "Accept", onclick: () => act(accept, result, `/api/tasks/${task.id}/accept`) });
  return h("article", { class: "card review" },
    h("div", { class: "card-head" }, h("span", { class: "chip wait", text: "To review" }), h("strong", { text: task.title }), h("span", { class: "muted", text: projectName })),
    report,
    (task.report || "").length > 280 && h("button", { type: "button", class: "link", text: opened.has(`all-${task.id}`) ? "Show less" : "Show all", onclick: (event) => {
      report.classList.toggle("clamp");
      const all = !report.classList.contains("clamp");
      if (all) opened.add(`all-${task.id}`);
      else opened.delete(`all-${task.id}`);
      event.currentTarget.textContent = all ? "Show less" : "Show all";
    } }),
    h("div", { class: "actions" }, accept, h("button", { type: "button", text: "Send back", onclick: () => { back.form.hidden = !back.form.hidden; back.input.focus(); } })),
    back.form, h("div", { class: "card-foot" }, result));
}

export function specCard(spec, project) {
  const result = h("span", { class: "result", "aria-live": "polite" });
  const base = `/api/projects/${project.id}/specs`;
  const comment = noteForm("Comment for the coordinator", "Send", (text, button) => act(button, result, `${base}/comment`, { file: spec.file, text }));
  const body = h("div", { class: "prose" });
  body.innerHTML = markdown(spec.body);
  const approve = h("button", { type: "button", class: "primary", text: "Approve", onclick: () => act(approve, result, `${base}/approve`, { file: spec.file }) });
  const live = Boolean(project.coordinator?.agent);
  return h("article", { class: "card spec" },
    h("div", { class: "card-head" }, h("span", { class: `chip ${spec.status === "draft" ? "need" : "calm"}`, text: spec.status }), h("strong", { text: spec.title }), h("span", { class: "muted", text: project.name })),
    remembered(h("details", { ontoggle: (event) => (event.currentTarget.open ? opened.add(spec.file) : opened.delete(spec.file)) },
      h("summary", { text: "Read the spec" }), body), spec.file),
    live && spec.status === "draft" ? h("div", { class: "actions" }, approve, h("button", { type: "button", text: "Comment", onclick: () => { comment.form.hidden = !comment.form.hidden; comment.input.focus(); } })) : null,
    live ? comment.form : h("p", { class: "muted small", text: "Start the project's coordinator to answer specs" }),
    h("div", { class: "card-foot" }, result));
}

// Specs are read over ssh, so each project's list is kept for a minute.
export function specsOf(project, onLoaded) {
  const cached = specCache.get(project.id);
  if (cached && Date.now() - cached.at < SPECS_FRESH_MS) return cached.specs;
  if (!cached?.loading) {
    specCache.set(project.id, { ...(cached ?? { specs: [] }), at: cached?.at ?? 0, loading: true });
    api(`/api/projects/${project.id}/specs`)
      .then(({ specs }) => specCache.set(project.id, { specs, at: Date.now(), loading: false }))
      .catch(() => specCache.set(project.id, { specs: cached?.specs ?? [], at: Date.now(), loading: false }))
      .finally(onLoaded);
  }
  return cached?.specs ?? [];
}

export function section(title, count, ...children) {
  return h("section", {}, h("h2", {}, title, count ? h("span", { class: "count", text: ` ${count}` }) : null), ...children);
}

export function renderNeeds(container, overview, refresh) {
  const waiting = overview.projects.map((p) => [p, p.agents.filter((a) => a.need)]).filter(([, agents]) => agents.length);
  const strays = overview.other.filter((a) => a.need);
  const agents = waiting.flatMap(([, list]) => list).concat(strays);
  const review = overview.projects.flatMap((p) => p.tasks.filter((t) => t.status === "review").map((t) => [t, p]));
  const drafts = overview.projects.filter((p) => p.coordinator?.agent)
    .flatMap((p) => specsOf(p, refresh).filter((s) => s.status === "draft").map((s) => [s, p]));
  const empty = !agents.length && !review.length && !drafts.length;
  fill(container, 
    empty ? h("p", { class: "empty big", text: "Nothing needs you" }) : null,
    agents.length ? section("Waiting for you", agents.length,
      waiting.map(([project, list]) => h("div", { class: "tree" }, projectHead(project),
        h("div", { class: "tree-body" }, list.map((a) => sessionRow(a, a.id === project.coordinator?.agent?.id ? "Coordinator" : null))))),
      strays.length ? h("div", { class: "tree" }, h("div", { class: "tree-body" }, strays.map((a) => sessionRow(a)))) : null) : null,
    drafts.length ? section("Specs to approve", drafts.length, h("div", { class: "cards" }, drafts.map(([s, p]) => specCard(s, p)))) : null,
    review.length ? section("Finished work", review.length, h("div", { class: "cards" }, review.map(([t, p]) => reviewCard(t, p.name)))) : null,
  );
}
