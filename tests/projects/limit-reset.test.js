import { test } from "node:test";
import assert from "node:assert/strict";
import { showsLimitReset, limitResetDue } from "../../mods/projects/coordinator-idle.js";

const prompt = [
  "● Building the deck",
  "",
  "  ⎿  You've hit your limit · resets 3pm",
  "",
  "  Usage limit has reset · enter to continue",
  "────────────────────────────────",
  "❯ ",
].join("\n");

test("the reset prompt is seen in the bottom lines", () => {
  assert.equal(showsLimitReset(prompt), true);
});

test("Claude Code's own continue message and other screens aren't", () => {
  const continued = "> Your claude.ai usage limit has reset. Continue the task you were working on when the limit was reached; do not repeat work that is already complete.\n❯ ";
  assert.equal(showsLimitReset(continued), false);
  assert.equal(showsLimitReset("You've hit your limit · resets 3pm\n❯ "), false);
  const scrolledAway = ["Usage limit has reset · enter to continue", ...Array.from({ length: 10 }, (_, i) => `line ${i}`)].join("\n");
  assert.equal(showsLimitReset(scrolledAway), false);
  assert.equal(showsLimitReset(null), false);
});

const worker = (fields = {}) => ({ terminal: "t5", app: "claude-code", agentStatus: "idle", statusAt: 100, task: { status: "doing" }, coordinator: null, ...fields });

test("one Enter per status stretch, for open tasks' agents and coordinators", () => {
  const pressed = new Map();
  assert.equal(limitResetDue(worker(), pressed), true);
  assert.equal(limitResetDue(worker({ task: null, coordinator: "p" }), pressed), true);
  pressed.set("t5", 100);
  assert.equal(limitResetDue(worker(), pressed), false);
  assert.equal(limitResetDue(worker({ statusAt: 200 }), pressed), true);
});

test("working agents, Done tasks, sessions of my own and other programs are left alone", () => {
  const pressed = new Map();
  assert.equal(limitResetDue(worker({ agentStatus: "working" }), pressed), false);
  assert.equal(limitResetDue(worker({ task: { status: "done" } }), pressed), false);
  assert.equal(limitResetDue(worker({ task: null }), pressed), false);
  assert.equal(limitResetDue(worker({ app: "pi" }), pressed), false);
});
