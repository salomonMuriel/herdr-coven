import { test } from "node:test";
import assert from "node:assert/strict";
import { idleState, showsUsageLimit, limitOver, waitsOnAnswer, parseMarks, IDLE_AFTER_MS } from "../../mods/projects/coordinator-idle.js";

const NOW = 1_000_000_000;
const task = (fields) => ({ id: "t1", title: "Task", status: "doing", report_kind: "note", reported_at: NOW - 3_600_000, ...fields });
const worker = (fields) => ({ terminal: "w1", coordinated: true, agentStatus: "idle", statusAt: NOW - IDLE_AFTER_MS, labels: {}, ...fields });

test("an idle worker is nudged after 10 min, not before", () => {
  assert.deepEqual(idleState(worker(), task(), {}, {}, NOW), { kind: "nudge" });
  assert.equal(idleState(worker({ statusAt: NOW - IDLE_AFTER_MS + 1 }), task(), {}, {}, NOW), null);
});

test("only coordinated workers In progress at their prompt are nudged", () => {
  assert.equal(idleState(worker({ agentStatus: "working" }), task(), {}, {}, NOW), null);
  assert.equal(idleState(worker({ agentStatus: "blocked" }), task(), {}, {}, NOW), null);
  assert.equal(idleState(worker({ coordinated: false }), task(), {}, {}, NOW), null);
  assert.equal(idleState(worker(), task({ status: "review" }), {}, {}, NOW), null);
  assert.deepEqual(idleState(worker({ agentStatus: "done" }), task(), {}, {}, NOW), { kind: "nudge" });
});

test("a worker waiting on an answer to its hb ask isn't nudged", () => {
  const asked = task({ report_kind: "ask", reported_at: NOW - IDLE_AFTER_MS - 30000 });
  assert.equal(idleState(worker(), asked, {}, {}, NOW), null);
  assert.equal(waitsOnAnswer(asked, worker(), { t1: { acted: NOW, told: 0 } }), true);
  const answered = { t1: { acted: NOW - IDLE_AFTER_MS - 1, told: NOW - IDLE_AFTER_MS - 1 } };
  assert.deepEqual(idleState(worker(), asked, answered, {}, NOW), { kind: "nudge" });
});

test("a worker that went idle long after its hb ask carried on, so it is nudged", () => {
  const asked = task({ report_kind: "ask", reported_at: NOW - 3 * IDLE_AFTER_MS });
  assert.deepEqual(idleState(worker(), asked, {}, {}, NOW), { kind: "nudge" });
});

test("one nudge per stretch without a report, then the coordinator's item 10 min later", () => {
  const nudged = (ago) => worker({ statusAt: NOW - 3 * IDLE_AFTER_MS, labels: { "herdr.nudged.at": String(NOW - ago) } });
  assert.equal(idleState(nudged(60000), task(), {}, {}, NOW), null);
  assert.deepEqual(idleState(nudged(IDLE_AFTER_MS), task(), {}, {}, NOW), { kind: "escalate", since: NOW - IDLE_AFTER_MS });
  assert.equal(idleState(worker(), task(), {}, { w1: NOW - 60000 }, NOW), null);
});

test("a report after the nudge allows a new nudge", () => {
  const w = worker({ labels: { "herdr.nudged.at": String(NOW - 5 * IDLE_AFTER_MS) } });
  assert.deepEqual(idleState(w, task({ reported_at: NOW - 2 * IDLE_AFTER_MS }), {}, {}, NOW), { kind: "nudge" });
});

test("the usage limit notice is read from the last lines", () => {
  assert.equal(showsUsageLimit("work\n\nYou've hit your limit · resets 4pm (America/Bogota)\n\n❯ \n"), true);
  assert.equal(showsUsageLimit("5-hour limit reached ∙ resets 2pm"), true);
  assert.equal(showsUsageLimit(`You've hit your limit · resets 4pm\n${"line\n".repeat(20)}`), false);
  assert.equal(showsUsageLimit("Added rateLimit reset handling to the API client"), false);
  assert.equal(showsUsageLimit("all done"), false);
});

test("the limit is over once a 5h reading below 100% comes after the notice", () => {
  const noticeAt = NOW - 60000;
  assert.equal(limitOver(null, noticeAt), false);
  assert.equal(limitOver({ five: 100, at: NOW }, noticeAt), false);
  assert.equal(limitOver({ five: 3, at: noticeAt - 1 }, noticeAt), false);
  assert.equal(limitOver({ five: null, week: 40, at: NOW }, noticeAt), false);
  assert.equal(limitOver({ five: 3, at: NOW }, noticeAt), true);
});

test("marks that aren't a JSON object read as none", () => {
  assert.deepEqual(parseMarks("[1]"), {});
  assert.deepEqual(parseMarks("nope"), {});
  assert.deepEqual(parseMarks('{"t1":{"acted":5}}'), { t1: { acted: 5 } });
});
