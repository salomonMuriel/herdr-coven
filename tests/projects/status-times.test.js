import { test } from "node:test";
import assert from "node:assert/strict";
import { withStatusTimes } from "../../mods/projects/status-times.js";
import { openItems } from "../../mods/projects/coordinator-items.js";
import { waitsOnAnswer } from "../../mods/projects/coordinator-idle.js";

const NOW = 1_000_000_000;
const task = { id: "t1", title: "Task", project_id: "p", status: "doing", report: null, report_kind: null, reported_at: null };
// As hc ls --json, and so terminals(), describes a worker waiting on its plan: no status_ms.
const listed = { address: "t68", status: "blocked", labels: { "herdr.ask": "plan" } };
// The fields model.js takes from the terminal.
const worker = (terminal) => ({
  terminal: terminal.address, coordinated: true, task, labels: terminal.labels,
  agentStatus: terminal.status, ask: terminal.labels["herdr.ask"], statusAt: terminal.status_ms ?? null,
});
const plansAt = (terminal, now) => openItems({ projectId: "p", tasks: [task], sessions: [worker(terminal)], now });

test("a plan waiting is an item when the terminal list has no status time", () => {
  assert.equal(plansAt(listed, NOW).length, 0);
  const [terminal] = withStatusTimes([listed], [{ address: "t68", status: "blocked", since: NOW - 60000 }], new Map(), NOW);
  assert.equal(terminal.status_ms, NOW - 60000);
  assert.deepEqual(plansAt(terminal, NOW).map((item) => item.key), [`blocked:t68:${NOW - 60000}`]);
});

test("without the core's time a status counts from the pass that first saw it", () => {
  const seen = new Map();
  const [first] = withStatusTimes([listed], [], seen, NOW);
  assert.equal(plansAt(first, NOW).length, 0);
  const [later] = withStatusTimes([listed], [], seen, NOW + 15000);
  assert.equal(later.status_ms, NOW);
  assert.equal(plansAt(later, NOW + 15000).length, 1);
});

test("the remembered time restarts with a new status, not when a done agent is looked at", () => {
  const seen = new Map();
  withStatusTimes([{ address: "t1", status: "done" }], [], seen, NOW);
  assert.equal(withStatusTimes([{ address: "t1", status: "idle" }], [], seen, NOW + 5000)[0].status_ms, NOW);
  assert.equal(withStatusTimes([{ address: "t1", status: "working" }], [], seen, NOW + 9000)[0].status_ms, NOW + 9000);
});

test("a status time the list does carry wins, and gone terminals are forgotten after a while", () => {
  const seen = new Map();
  const [terminal] = withStatusTimes([{ ...listed, status_ms: NOW - 5 }], [{ address: "t68", status: "blocked", since: NOW - 9 }], seen, NOW);
  assert.equal(terminal.status_ms, NOW - 5);
  withStatusTimes([], [], seen, NOW + 1);
  assert.equal(seen.size, 1);
  withStatusTimes([], [], seen, NOW + 120001);
  assert.equal(seen.size, 0);
  const [shell] = withStatusTimes([{ address: "t5", status: null }], [], seen, NOW);
  assert.equal(shell.status_ms, undefined);
});

test("a terminal missing for one pass keeps its time, so its item keeps its key", () => {
  const seen = new Map();
  withStatusTimes([listed], [], seen, NOW);
  withStatusTimes([], [], seen, NOW + 10000);
  assert.equal(withStatusTimes([listed], [], seen, NOW + 20000)[0].status_ms, NOW);
});

test("the core's time counts only while the agent list shows the same status", () => {
  const seen = new Map();
  const stale = { address: "t68", status: "working", since: NOW - 300000 };
  assert.equal(withStatusTimes([listed], [stale], seen, NOW)[0].status_ms, NOW);
});

test("a new prompt or turn starts a new stretch with no other status seen between", () => {
  const seen = new Map();
  withStatusTimes([{ ...listed, turn: 3 }], [], seen, NOW);
  assert.equal(withStatusTimes([{ ...listed, turn: 4 }], [], seen, NOW + 10000)[0].status_ms, NOW + 10000);
  const question = { ...listed, turn: 4, labels: { "herdr.ask": "question" } };
  assert.equal(withStatusTimes([question], [], seen, NOW + 20000)[0].status_ms, NOW + 20000);
});

test("a time first seen after a restart doesn't count as the worker carrying on past its ask", () => {
  const asked = { ...task, report_kind: "ask", report: "Which DB?", reported_at: NOW - 3600000 };
  const seen = new Map();
  const [idle] = withStatusTimes([{ address: "t68", status: "idle", labels: {} }], [], seen, NOW);
  assert.equal(idle.status_approx, true);
  const s = { ...worker(idle), statusApprox: idle.status_approx };
  assert.equal(waitsOnAnswer(asked, s, {}), true);
  assert.equal(waitsOnAnswer(asked, { ...s, statusApprox: false }, {}), false);
});
