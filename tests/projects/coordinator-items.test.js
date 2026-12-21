import { test } from "node:test";
import assert from "node:assert/strict";
import { openItems, reminderPlan, rememberItems, boardMessage, freshLine, FIRST_REMINDER_MS, REMINDER_EVERY_MS } from "../../mods/projects/coordinator-items.js";

const NOW = 1_000_000_000;
const task = (fields) => ({ id: "t1", title: "Task", project_id: "p", status: "doing", report: null, report_kind: null, reported_at: null, ...fields });
const worker = (t, fields) => ({ terminal: "w1", coordinated: true, task: t, agentStatus: "working", statusAt: NOW - 1000, labels: {}, ...fields });
const keys = (items) => items.map((item) => item.key.split(":")[0]);

test("a question is open until someone answers it", () => {
  const asked = task({ report_kind: "ask", report: "Which DB?", reported_at: NOW - 5000 });
  assert.deepEqual(keys(openItems({ projectId: "p", tasks: [asked], sessions: [], now: NOW })), ["ask"]);
  const told = { t1: { acted: NOW - 1000, told: NOW - 1000 } };
  assert.deepEqual(openItems({ projectId: "p", tasks: [asked], sessions: [], marks: told, now: NOW }), []);
  const said = worker(asked, { labels: { "herdr.person.said": JSON.stringify([{ at: NOW - 100, text: "Neon" }]) } });
  assert.deepEqual(openItems({ projectId: "p", tasks: [asked], sessions: [said], now: NOW }), []);
});

test("a failed start is open only while the task is To do", () => {
  const failed = task({ status: "todo", report_kind: "ask", report: "Couldn't start in the run: no slot", reported_at: NOW - 5000 });
  assert.equal(openItems({ projectId: "p", tasks: [failed], sessions: [], now: NOW }).length, 1);
  assert.equal(openItems({ projectId: "p", tasks: [{ ...failed, status: "doing" }], sessions: [], now: NOW }).length, 0);
  const asked = task({ report_kind: "ask", report: "Couldn't start the container. Rootless?", reported_at: NOW - 5000 });
  assert.equal(openItems({ projectId: "p", tasks: [asked], sessions: [], now: NOW }).length, 1);
});

test("a session the person runs himself isn't the coordinator's", () => {
  const asked = task({ report_kind: "ask", report: "Which table?", reported_at: NOW - 5000 });
  const own = worker(asked, { coordinated: false });
  assert.equal(openItems({ projectId: "p", tasks: [asked], sessions: [own], now: NOW }).length, 0);
});

test("a finished task in Review is open until the coordinator acts on it after it finished", () => {
  const review = task({ status: "review", report_kind: "done", report: "Built it", reported_at: NOW - 5000 });
  assert.deepEqual(keys(openItems({ projectId: "p", tasks: [review], sessions: [], now: NOW })), ["review"]);
  const before = { t1: { acted: NOW - 9000 } };
  assert.equal(openItems({ projectId: "p", tasks: [review], sessions: [], marks: before, now: NOW }).length, 1);
  const after = { t1: { acted: NOW - 1000 } };
  assert.equal(openItems({ projectId: "p", tasks: [review], sessions: [], marks: after, now: NOW }).length, 0);
});

test("other projects' tasks aren't this coordinator's", () => {
  const review = task({ project_id: "q", status: "review", report_kind: "done", reported_at: NOW });
  assert.equal(openItems({ projectId: "p", tasks: [review], sessions: [], now: NOW }).length, 0);
});

test("a plan waits 15 s and another prompt 2 min", () => {
  const t = task();
  const plan = (age) => worker(t, { agentStatus: "blocked", ask: "plan", statusAt: NOW - age });
  assert.equal(openItems({ projectId: "p", tasks: [t], sessions: [plan(10000)], now: NOW }).length, 0);
  assert.deepEqual(keys(openItems({ projectId: "p", tasks: [t], sessions: [plan(15000)], now: NOW })), ["blocked"]);
  const prompt = (age) => worker(t, { agentStatus: "blocked", ask: "permission", statusAt: NOW - age });
  assert.equal(openItems({ projectId: "p", tasks: [t], sessions: [prompt(60000)], now: NOW }).length, 0);
  assert.equal(openItems({ projectId: "p", tasks: [t], sessions: [prompt(120000)], now: NOW }).length, 1);
});

test("a block the coordinator passed on leaves its list", () => {
  const t = task();
  const plan = worker(t, { agentStatus: "blocked", ask: "plan", statusAt: NOW - 60000 });
  assert.equal(openItems({ projectId: "p", tasks: [t], sessions: [plan], marks: { t1: { acted: NOW - 1000 } }, now: NOW }).length, 0);
});

test("a worker still idle 10 min after its nudge becomes an item", () => {
  const t = task({ reported_at: NOW - 3_600_000, report_kind: "note" });
  const idle = (nudgedAgo) => worker(t, { agentStatus: "idle", statusAt: NOW - 3_000_000, labels: { "herdr.nudged.at": String(NOW - nudgedAgo) } });
  assert.equal(openItems({ projectId: "p", tasks: [t], sessions: [idle(5 * 60000)], now: NOW }).length, 0);
  assert.deepEqual(keys(openItems({ projectId: "p", tasks: [t], sessions: [idle(10 * 60000)], now: NOW })), ["idle"]);
});

test("a new item goes at once; reminders come at 10 min, then every 30 min, all together", () => {
  const a = { key: "a", line: "A" };
  const b = { key: "b", line: "B" };
  assert.deepEqual(reminderPlan([a], {}, NOW), { fresh: [a], still: [] });
  let memory = rememberItems({}, [a], { fresh: [a] }, NOW);
  const later = NOW + 5 * 60000;
  memory = rememberItems(memory, [a, b], { fresh: [b] }, later);
  assert.deepEqual(reminderPlan([a, b], memory, NOW + FIRST_REMINDER_MS - 1).still, []);
  const due = NOW + FIRST_REMINDER_MS;
  const plan = reminderPlan([a, b], memory, due);
  assert.deepEqual(plan.still, [a, b]);
  memory = rememberItems(memory, [a, b], plan, due);
  assert.deepEqual(reminderPlan([a, b], memory, due + REMINDER_EVERY_MS - 1).still, []);
  assert.deepEqual(reminderPlan([a, b], memory, due + REMINDER_EVERY_MS).still, [a, b]);
});

test("no reminder while the coordinator works, and nothing when nothing is open", () => {
  const a = { key: "a", line: "A" };
  const memory = { a: { sentAt: NOW - FIRST_REMINDER_MS } };
  assert.deepEqual(reminderPlan([a], memory, NOW, false), { fresh: [], still: [] });
  assert.deepEqual(reminderPlan([], memory, NOW), { fresh: [], still: [] });
  assert.equal(boardMessage([], [], "[board]", "hint"), "");
});

test("an unsent item stays fresh, and a cleared one is forgotten after a grace period", () => {
  const a = { key: "a", line: "A" };
  assert.deepEqual(rememberItems({}, [a], {}, NOW), {});
  const memory = rememberItems({ a: { sentAt: NOW } }, [], {}, NOW);
  assert.ok(memory.a.goneAt);
  assert.deepEqual(reminderPlan([a], memory, NOW + 1000).fresh, []);
  assert.deepEqual(rememberItems(memory, [], {}, NOW + 3 * 60000), {});
});

test("a restarted window finds open items again and sends them", () => {
  const review = task({ status: "review", report_kind: "done", reported_at: NOW - 3_600_000 });
  const items = openItems({ projectId: "p", tasks: [review], sessions: [], now: NOW });
  assert.equal(reminderPlan(items, undefined, NOW).fresh.length, 1);
});

test("the message lists still-open items under one heading", () => {
  const text = boardMessage(["New"], [{ line: "A" }, { line: "B" }], "[board]", "hint");
  assert.equal(text, "[board] New\nStill open:\n- A\n- B\n(hint)");
  assert.equal(boardMessage([], [{ line: "A" }], "[board]", "hint"), "[board] Still open:\n- A\n(hint)");
});

test("a permission prompt carries where to read its pending call; a question doesn't", () => {
  const t = task({});
  const labels = { "herdr.claude-session": "s1" };
  const prompt = worker(t, { agentStatus: "blocked", ask: "permission", statusAt: NOW - 200000, machine: "laptop", cwd: "/w", labels });
  const [item] = openItems({ projectId: "p", tasks: [t], sessions: [prompt], now: NOW });
  assert.deepEqual(item.call, { machine: "laptop", cwd: "/w", sessionId: "s1" });
  assert.match(item.line, /hc keys w1 <key>/);
  const question = worker(t, { agentStatus: "blocked", ask: "question", statusAt: NOW - 200000 });
  assert.equal(openItems({ projectId: "p", tasks: [t], sessions: [question], now: NOW })[0].call, undefined);
});

test("the call goes with the first message only, not with reminders", () => {
  const item = { key: "blocked:w1:1", line: "Task is blocked on a permission prompt.", detail: "Tool: Bash\nInput:\nls" };
  assert.equal(freshLine(item), "Task is blocked on a permission prompt.\nTool: Bash\nInput:\nls");
  assert.doesNotMatch(boardMessage([], [item], "[board]", "hint"), /Tool: Bash/);
});
