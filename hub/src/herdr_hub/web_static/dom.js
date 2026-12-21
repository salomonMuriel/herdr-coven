// Small DOM helpers shared by the page's views.
export function h(tag, props = {}, ...children) {
  const element = document.createElement(tag);
  for (const [key, value] of Object.entries(props ?? {})) {
    if (value == null || value === false) continue;
    if (key === "class") element.className = value;
    else if (key === "text") element.textContent = value;
    else if (key.startsWith("on")) element.addEventListener(key.slice(2).toLowerCase(), value);
    else element.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat()) {
    if (child == null || child === false) continue;
    element.append(child instanceof Node ? child : String(child));
  }
  return element;
}

export function navigate(path) {
  if (location.pathname === path) return;
  history.pushState({}, "", path);
  window.dispatchEvent(new Event("route"));
}

export function link(path, props, ...children) {
  return h("a", { ...props, href: path, onclick: (event) => {
    if (event.metaKey || event.ctrlKey) return;
    event.preventDefault();
    navigate(path);
  } }, ...children);
}

export const agentPath = (agent) => `/agents/${encodeURIComponent(agent.machine)}/${encodeURIComponent(agent.address)}`;

export function ago(ms) {
  if (!ms) return "";
  const minutes = Math.floor((Date.now() - ms) / 60000);
  if (minutes < 1) return "now";
  if (minutes < 60) return `${minutes}m`;
  const hours = Math.floor(minutes / 60);
  return hours < 24 ? `${hours}h` : `${Math.floor(hours / 24)}d`;
}

const ASK_LABEL = { plan: "Plan to approve", question: "Has a question", permission: "Needs permission" };

// What an agent's status chip says, and its tone: "need" (pink), "wait" (orange) or "calm".
export function statusOf(agent) {
  if (agent.approval) return { text: "Needs permission", tone: "need" };
  if (agent.need === "blocked") return { text: ASK_LABEL[agent.ask] ?? "Needs you", tone: "need" };
  if (agent.need === "waiting") return { text: "Waiting on you", tone: "wait" };
  if (agent.state === "working") return { text: "Working", tone: "work" };
  return { text: agent.state === "done" ? "Finished" : agent.state ?? "Idle", tone: "calm" };
}

export const chip = (status) => h("span", { class: `chip ${status.tone}`, text: status.text });

// A view re-renders on each poll unless the person is typing in it.
export function isTyping(container) {
  const active = document.activeElement;
  if (active && container.contains(active) && ["INPUT", "TEXTAREA", "SELECT"].includes(active.tagName)) return true;
  return [...container.querySelectorAll("textarea, input")].some((field) => field.value.trim() !== "");
}

// replaceChildren, skipping the null and false a view uses for sections it leaves out.
export function fill(container, ...children) {
  container.replaceChildren(...children.flat().filter((child) => child != null && child !== false));
}
