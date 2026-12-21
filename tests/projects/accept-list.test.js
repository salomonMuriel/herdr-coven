import { test } from "node:test";
import assert from "node:assert/strict";
import { waitsForAccept, countToAccept, waitingForYou, answerKey, firstLine } from "../../mods/projects/accept-list.js";

const task = (id, fields = {}) => ({ id, status: "review", accepted: false, reported_at: 100, updated: 50, ...fields });

test("only Review tasks not yet accepted wait for the person", () => {
  assert.equal(waitsForAccept(task("a")), true);
  assert.equal(waitsForAccept(task("b", { accepted: true })), false);
  assert.equal(waitsForAccept(task("c", { status: "doing" })), false);
  assert.equal(countToAccept([task("a"), task("b", { accepted: true }), task("c", { status: "done" })]), 1);
  assert.equal(countToAccept([]), 0);
});

test("waiting for you spans projects, the longest waiting first", () => {
  const one = { project: { id: "p1" }, tasks: [task("new", { reported_at: 300 }), task("todo", { status: "todo" })] };
  const two = { project: { id: "p2" }, tasks: [task("old", { reported_at: 100 }), task("unreported", { reported_at: null, updated: 200 })] };
  const waiting = waitingForYou([one, two]);
  assert.deepEqual(waiting.map((w) => w.task.id), ["old", "unreported", "new"]);
  assert.equal(waiting[2].group, one);
});

test("an answer belongs to one report", () => {
  assert.notEqual(answerKey(task("a", { reported_at: 1 })), answerKey(task("a", { reported_at: 2 })));
  assert.equal(answerKey(task("a", { reported_at: null })), "a:0");
});

test("the summary is the report's first line", () => {
  assert.equal(firstLine("Built it\nVerified: tests"), "Built it");
  assert.equal(firstLine(null), "");
});
