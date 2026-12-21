import { test } from "node:test";
import assert from "node:assert/strict";
import { terminalTree, closable, QUIET_MS } from "../../mods/projects/close-rules.js";
import { passGate } from "../../mods/projects/pass-gate.js";

const NOW = 1_000_000_000;
const QUIET_SINCE = NOW - QUIET_MS - 1000;
const agent = { address: "t7c", status: "done", status_ms: QUIET_SINCE, parent: null };
const others = [
  { address: "t80", status: null, parent: null },
  { address: "t81", status: "working", status_ms: NOW, parent: "t7c" },
  { address: "t82", status: null, parent: "t81" },
];
const session = (fields = {}) => ({ status: "idle", inView: false, own: ["t7c"], now: NOW, ...fields });

test("the tree holds the tab's terminals and every helper below them", () => {
  assert.deepEqual(terminalTree(["t7c"], [agent, ...others]).map((t) => t.address), ["t7c", "t81", "t82"]);
});

test("a quiet agent's session closes even when a helper it left behind is still working", () => {
  const tree = terminalTree(["t7c"], [agent, ...others]);
  assert.equal(closable(session({ tree })), true);
});

test("a busy or just-finished agent, or a session in view, waits", () => {
  const tree = (fields) => [{ ...agent, ...fields }];
  assert.equal(closable(session({ tree: tree({ status: "working" }) })), false);
  assert.equal(closable(session({ tree: tree({ status: "blocked" }) })), false);
  assert.equal(closable(session({ tree: tree({ status_ms: NOW - 1000 }) })), false);
  assert.equal(closable(session({ status: "working", tree: tree({}) })), false);
  assert.equal(closable(session({ inView: true, tree: tree({}) })), false);
});

// The case that kept t7c, t7j and t7k open: a cleanup pass whose exec never came back held the
// gate, and session closing ran inside that pass.
test("a pass that never settles stops blocking later passes after the deadline", () => {
  const gate = passGate(600000);
  const stuck = gate.enter(NOW);
  assert.ok(stuck);
  assert.equal(gate.enter(NOW + 10000), null);
  const next = gate.enter(NOW + 600000);
  assert.ok(next);
  assert.equal(next.stalled, true);
  gate.leave(stuck);
  assert.equal(gate.enter(NOW + 610000), null);
  gate.leave(next);
  assert.equal(gate.enter(NOW + 620000).stalled, false);
});
