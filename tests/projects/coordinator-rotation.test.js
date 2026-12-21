import { test } from "node:test";
import assert from "node:assert/strict";
import { rotationStep, rotateItem, freshCtx, rotateRequest, rotationAsked, parseRotateLabel, QUIET_AFTER_MS, ROTATE_ITEM_AFTER_MS } from "../../mods/projects/coordinator-rotation.js";
import { reminderPlan } from "../../mods/projects/coordinator-items.js";

const NOW = 1_000_000_000;
const state = (fields) => ({ ctx: 80, askedAt: 0, rotating: false, agentStatus: "idle", personAt: 0, hasNotes: true, now: NOW, ...fields });

test("the request goes at 75% or more when the moment is quiet", () => {
  assert.equal(rotationStep(state({ ctx: 74 })), null);
  assert.equal(rotationStep(state({ ctx: 75 })), "request");
  assert.equal(rotationStep(state({ ctx: 92, agentStatus: "done" })), "request");
});

test("a working or blocked coordinator isn't asked", () => {
  assert.equal(rotationStep(state({ agentStatus: "working" })), null);
  assert.equal(rotationStep(state({ agentStatus: "blocked" })), null);
});

test("the request waits 10 minutes after the person last typed to it", () => {
  assert.equal(rotationStep(state({ personAt: NOW - QUIET_AFTER_MS + 1 })), null);
  assert.equal(rotationStep(state({ personAt: NOW - QUIET_AFTER_MS })), "request");
});

test("one request per episode, which ends once the context drops", () => {
  assert.equal(rotationStep(state({ askedAt: NOW - 1000 })), null);
  assert.equal(rotationStep(state({ ctx: 12, askedAt: NOW - 1000 })), "end");
  assert.equal(rotationStep(state({ ctx: 12 })), null);
  assert.equal(rotationStep(state({ rotating: true })), null);
});

test("a coordinator without a notes folder or a context reading is never asked", () => {
  assert.equal(rotationStep(state({ hasNotes: false })), null);
  assert.equal(rotationStep(state({ hasNotes: false, ctx: 12, askedAt: NOW - 1000 })), null);
  assert.equal(rotationStep(state({ ctx: null })), null);
});

test("the request says the context and what to do", () => {
  assert.equal(rotateRequest(81), "Your context is at 81%. Update now.md, commit, then run hb rotate.");
});

test("an unanswered request becomes an item after 15 minutes", () => {
  const asked = NOW - ROTATE_ITEM_AFTER_MS;
  const fields = { terminal: "t1", ctx: 82, askedAt: asked, rotating: false };
  assert.equal(rotateItem({ ...fields, now: NOW - 1 }), null);
  const item = rotateItem({ ...fields, now: NOW });
  assert.equal(item.key, `rotate:t1:${asked}`);
  assert.equal(item.since, asked);
  assert.match(item.line, /82%.*hb rotate/);
  assert.deepEqual(reminderPlan([item], {}, NOW).fresh, [item]);
});

test("no item once hb rotate ran, the context dropped or nothing was asked", () => {
  const fields = { terminal: "t1", ctx: 82, askedAt: NOW - ROTATE_ITEM_AFTER_MS, rotating: false, now: NOW };
  assert.equal(rotateItem({ ...fields, rotating: true }), null);
  assert.equal(rotateItem({ ...fields, ctx: 20 }), null);
  assert.equal(rotateItem({ ...fields, ctx: null }), null);
  assert.equal(rotateItem({ ...fields, askedAt: 0 }), null);
});

test("a reading from before the last rotation is ignored", () => {
  assert.equal(freshCtx({ ctx: 80, at: NOW - 10 }, NOW), null);
  assert.equal(freshCtx({ ctx: 9, at: NOW + 10 }, NOW), 9);
  assert.equal(freshCtx({ ctx: 80, at: NOW }), 80);
  assert.equal(freshCtx({ ctx: null, at: NOW }), null);
  assert.equal(freshCtx(null), null);
});

test("hb rotate's label holds only for the session that set it, and only once", () => {
  assert.equal(rotationAsked(`${NOW}:s1`, "s1"), true);
  assert.equal(rotationAsked(`${NOW}:s1`, "s2"), false);
  assert.equal(rotationAsked(`${NOW}:s1`, "s1", NOW), false);
  assert.equal(rotationAsked(`${NOW}:`, "s1"), true);
  assert.equal(rotationAsked("", "s1"), false);
  assert.deepEqual(parseRotateLabel(`${NOW}:a:b`), { at: NOW, session: "a:b" });
});
