import { test } from "node:test";
import assert from "node:assert/strict";
import { agentCounts, coordinatorState, goalCounts, overviewRows, lastActivity } from "../../mods/projects/overview.js";

const NOW = 1_000_000_000;
const agent = (fields) => ({ id: "s", terminal: "t", program: { agent: true }, status: "idle", ...fields });
const group = (id, { sessions = [], tasks = [] } = {}) => ({
  project: { id, name: id }, sessions, tasks, coordinator: sessions.find((s) => s.coordinator) ?? null,
});

test("agent counts leave out the coordinator and plain shells", () => {
  const g = group("p", { sessions: [
    agent({ id: "c", coordinator: "p", status: "working" }),
    agent({ id: "a", status: "working" }),
    agent({ id: "b", status: "blocked" }),
    agent({ id: "d", status: "done" }),
    { id: "shell", terminal: "t", program: { shell: true }, status: "idle" },
    agent({ id: "remote", program: null, app: "codex", status: "idle" }),
  ] });
  assert.deepEqual(agentCounts(g), { working: 1, blocked: 1, idle: 2, total: 4 });
});

test("the coordinator's state", () => {
  const c = agent({ id: "c", coordinator: "p", status: "working" });
  assert.equal(coordinatorState(group("p"), new Set()), "none");
  assert.equal(coordinatorState(group("p", { sessions: [c] }), new Set()), "working");
  assert.equal(coordinatorState(group("p", { sessions: [{ ...c, status: "idle" }] }), new Set()), "idle");
  assert.equal(coordinatorState(group("p", { sessions: [c] }), new Set(["c"])), "needs");
});

test("goals count open and done tasks, active goals only", () => {
  const goals = [{ id: "g1", title: "Launch", status: "active" }, { id: "g2", title: "Old", status: "done" }];
  const tasks = [
    { goal_id: "g1", status: "todo" }, { goal_id: "g1", status: "review" }, { goal_id: "g1", status: "done" },
    { goal_id: "g2", status: "done" }, { goal_id: null, status: "todo" },
  ];
  assert.deepEqual(goalCounts(goals, tasks), [{ id: "g1", title: "Launch", open: 2, done: 1 }]);
});

test("a working session counts as activity now", () => {
  const busy = group("p", { sessions: [agent({ status: "working", statusAt: 5 })], tasks: [{ updated: 10 }] });
  assert.equal(lastActivity(busy, NOW), NOW);
  const quiet = group("q", { sessions: [agent({ statusAt: 50 })], tasks: [{ updated: 10, reported_at: 70 }] });
  assert.equal(lastActivity(quiet, NOW), 70);
  assert.equal(lastActivity(group("r"), NOW), 0);
});

test("rows put the coordinators that need you first, then the most recent", () => {
  const asking = agent({ id: "c1", coordinator: "a", coordinatorAsk: "Which DB?", doing: "Which DB?", statusAt: 1 });
  const groups = [
    group("old", { tasks: [{ status: "todo", updated: 100 }] }),
    group("a", { sessions: [asking] }),
    group("new", { tasks: [{ status: "review", updated: 900 }, { status: "doing", updated: 50 }] }),
  ];
  const rows = overviewRows(groups, {
    needing: new Set(["c1"]),
    coordinators: [{ project_id: "a", note: "Planning the release" }],
    now: NOW,
  });
  assert.deepEqual(rows.map((r) => r.project.id), ["a", "new", "old"]);
  assert.equal(rows[0].state, "needs");
  assert.equal(rows[0].question, "Which DB?");
  assert.equal(rows[0].note, "Planning the release");
  assert.deepEqual(rows[1].tasks, { review: 1, doing: 1, todo: 0 });
  assert.equal(rows[2].state, "none");
});

test("a blocked coordinator's question names the prompt, and its ask is not repeated as the note", () => {
  const blocked = agent({ id: "c", coordinator: "p", agentStatus: "blocked", status: "blocked", ask: "plan", coordinatorAsk: "Ship it?", doing: "Ship it?" });
  const [row] = overviewRows([group("p", { sessions: [blocked] })], { needing: new Set(["c"]), now: NOW });
  assert.equal(row.question, "Plan needs approval");
  assert.equal(row.note, null);
});
