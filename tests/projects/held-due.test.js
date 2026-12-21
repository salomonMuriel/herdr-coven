import { test } from "node:test";
import assert from "node:assert/strict";
import { dueMessages, sentKey } from "../../mods/projects/held-due.js";

const session = (fields) => ({ terminal: "t5", agentStatus: "working", labels: {}, ...fields });
const held = { "herdr.held.200": "[coordinator] second", "herdr.held.100": "[coordinator] first", "herdr.ask": "permission", "herdr.held.300": "" };

test("held messages wait while the agent is blocked, and never go to a terminal whose agent exited", () => {
  assert.deepEqual(dueMessages(session({ agentStatus: "blocked", labels: held })), []);
  assert.deepEqual(dueMessages(session({ agentStatus: null, labels: held })), []);
});

test("once the prompt clears they go oldest first, each whole", () => {
  const due = dueMessages(session({ labels: held }));
  assert.deepEqual(due.map((m) => m.text), ["[coordinator] first", "[coordinator] second"]);
});

test("a message already sent isn't sent again while its label lingers", () => {
  const due = dueMessages(session({ agentStatus: "idle", labels: held }), new Set([sentKey("t5", "herdr.held.100")]));
  assert.deepEqual(due.map((m) => m.key), ["herdr.held.200"]);
});
