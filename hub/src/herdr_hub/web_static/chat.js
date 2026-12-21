// One agent's conversation: its Claude Code transcript as chat, or its screen for other
// agents, with the approval box, prompt keys while it's blocked, and a composer.
import { api, showResult } from "./api.js";
import { h, link, statusOf, chip, fill } from "./dom.js";
import { markdown } from "./markdown.js";
import { setupApproval, fillApproval } from "./approval.js";

const KEYS = [["1", "1"], ["2", "2"], ["3", "3"], ["4", "4"], ["up", "↑"], ["down", "↓"], ["tab", "Tab"], ["shift+tab", "⇧Tab"], ["enter", "Enter"], ["esc", "Esc"], ["ctrl+c", "Ctrl+C"]];
const TOOLS_SHOWN = 3;

let chat = null;

function toolGroup(tools) {
  const lines = tools.map((tool) => h("div", { class: "tool" }, h("span", { class: "tool-name", text: tool.name }), " ", tool.text));
  if (tools.length <= TOOLS_SHOWN) return h("div", { class: "tools" }, lines);
  return h("details", { class: "tools" }, h("summary", { text: `${tools.length} tool calls` }), lines);
}

function messageNodes(items) {
  const nodes = [];
  let tools = [];
  const flush = () => {
    if (tools.length) nodes.push(toolGroup(tools));
    tools = [];
  };
  for (const item of items) {
    if (item.role === "tool") {
      tools.push(item);
      continue;
    }
    flush();
    const bubble = h("div", { class: `bubble ${item.role}` });
    bubble.innerHTML = markdown(item.text);
    nodes.push(bubble);
  }
  flush();
  return nodes;
}

function fingerprint(items) {
  const last = items.at(-1);
  return `${items.length}|${last?.role}|${last?.text?.length}`;
}

async function loadConversation() {
  const { agent, log } = chat;
  const base = `${encodeURIComponent(agent.machine)}/${encodeURIComponent(agent.address)}`;
  const atBottom = log.scrollHeight - log.scrollTop - log.clientHeight < 40;
  try {
    const { items } = chat.screenMode ? { items: null } : await api(`/api/transcript/${base}`);
    if (items && items.length) {
      const key = fingerprint(items);
      if (key !== chat.key) {
        chat.key = key;
        fill(log, ...messageNodes(items));
        if (atBottom || !chat.loaded) log.scrollTop = log.scrollHeight;
      }
    } else {
      const { lines } = await api(`/api/screen/${base}`);
      chat.key = null;
      fill(log, h("pre", { class: "screen", text: lines.join("\n") }));
      log.scrollTop = log.scrollHeight;
    }
    chat.loaded = true;
  } catch (error) {
    fill(log, h("p", { class: "empty", text: error.message }));
  }
}

async function send(force = false) {
  const text = chat.input.value.trim();
  if (!text) return;
  chat.force.hidden = true;
  try {
    await api("/api/send", { machine: chat.agent.machine, address: chat.agent.address, text, force });
    chat.input.value = "";
    showResult(chat.result, "Sent");
    setTimeout(loadConversation, 1200);
  } catch (error) {
    showResult(chat.result, error.message, true);
    chat.force.hidden = force || chat.agent.state !== "blocked";
  }
}

async function press(keys) {
  try {
    await api("/api/keys", { machine: chat.agent.machine, address: chat.agent.address, keys: [keys] });
    showResult(chat.result, `Pressed ${keys}`);
    setTimeout(loadConversation, 800);
  } catch (error) {
    showResult(chat.result, error.message, true);
  }
}

function approvalBox() {
  return h("div", { class: "approval", hidden: true },
    h("p", { class: "approval-summary" }),
    h("pre", { class: "approval-detail" }),
    h("input", { class: "approval-reason", placeholder: "Reason, if you deny", maxlength: "2000" }),
    h("div", { class: "approval-buttons" },
      h("button", { type: "button", class: "allow", text: "Allow" }),
      h("button", { type: "button", class: "always", hidden: true }),
      h("button", { type: "button", class: "deny danger", text: "Deny" })));
}

function build(container, agent, back) {
  const log = h("div", { class: "log" });
  const input = h("textarea", { rows: "1", placeholder: "Message", onkeydown: (event) => {
    if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) send();
  }, oninput: () => {
    input.style.height = "auto";
    input.style.height = `${Math.min(input.scrollHeight, 200)}px`;
  } });
  const result = h("span", { class: "result", "aria-live": "polite" });
  const force = h("button", { type: "button", class: "link", hidden: true, text: "Send anyway", onclick: () => send(true) });
  const keys = h("div", { class: "keys", hidden: true }, KEYS.map(([key, label]) => h("button", { type: "button", class: key === "ctrl+c" ? "danger" : "", text: label, onclick: () => press(key) })));
  const status = h("div", { class: "chat-status" });
  const screenToggle = h("button", { type: "button", class: "link", text: "Screen", onclick: () => {
    chat.screenMode = !chat.screenMode;
    screenToggle.textContent = chat.screenMode ? "Conversation" : "Screen";
    chat.key = null;
    loadConversation();
  } });
  const element = h("section", { class: "chat" },
    h("header", { class: "chat-head" },
      link(back.path, { class: "back", "aria-label": "Back" }, "‹ ", back.label),
      h("div", { class: "chat-title" }, h("strong", { class: "title" }), status),
      screenToggle),
    log,
    h("div", { class: "composer" }, approvalBox(), keys,
      h("form", { class: "reply", onsubmit: (event) => { event.preventDefault(); send(); } }, input, h("button", { type: "submit", text: "Send" })),
      h("div", { class: "card-foot" }, result, force)));
  fill(container, element);
  chat = { agent, element, log, input, result, force, keys, status, key: null, loaded: false, screenMode: false, polledAt: 0 };
  setupApproval(chat);
}

function fillHeader(agent) {
  chat.agent = agent;
  const state = statusOf(agent);
  chat.element.querySelector(".title").textContent = agent.task_title || agent.title;
  fill(chat.status, chip(state), h("span", { class: "muted", text: ` ${agent.machine}/${agent.address}${agent.msg ? ` · ${agent.msg}` : ""}` }));
  chat.keys.hidden = agent.state !== "blocked";
  fillApproval(chat, agent.approval);
}

// Called on every poll with the agent's latest view; reloads the conversation when it changed.
export function renderChat(container, agent, back) {
  if (!agent) {
    chat = null;
    fill(container, h("p", { class: "empty", text: "This agent isn't running" }), link(back.path, { class: "back" }, "‹ ", back.label));
    return;
  }
  const fresh = !chat || chat.agent.id !== agent.id || !container.contains(chat.element);
  if (fresh) build(container, agent, back);
  const moved = fresh || chat.agent.status_ms !== agent.status_ms || chat.agent.turn !== agent.turn || chat.agent.state !== agent.state;
  fillHeader(agent);
  const since = Date.now() - chat.polledAt;
  if (moved || (agent.state === "working" && since > 6000) || since > 15000) {
    chat.polledAt = Date.now();
    loadConversation();
  }
}

export const leaveChat = () => { chat = null; };
