import { test } from "node:test";
import assert from "node:assert/strict";
import { followKey, railTarget, RAIL_HOLD_MS } from "../../mods/projects/follow-rule.js";

const NOW = 1_000_000_000;
const LONG_AGO = NOW - RAIL_HOLD_MS;

test("the rail moves to the session's project", () => {
  assert.equal(railTarget("p1", { id: "s", projectId: "p2" }, LONG_AGO, NOW), "p2");
  assert.equal(railTarget("p1", { id: "s", projectId: "p1" }, LONG_AGO, NOW), null);
});

test("a session outside every project moves the rail to Not in a project", () => {
  assert.equal(railTarget("p1", { id: "s", projectId: null }, LONG_AGO, NOW), "loose");
  assert.equal(railTarget("loose", { id: "s", projectId: null }, LONG_AGO, NOW), null);
  assert.equal(railTarget("loose", { id: "s", projectId: "p1" }, LONG_AGO, NOW), "p1");
});

test("All stays All", () => {
  assert.equal(railTarget("all", { id: "s", projectId: "p2" }, LONG_AGO, NOW), null);
});

test("a mark picked in the last 5 s holds", () => {
  assert.equal(railTarget("p1", { id: "s", projectId: "p2" }, NOW - RAIL_HOLD_MS + 1, NOW), null);
});

test("no active session leaves the rail alone", () => {
  assert.equal(railTarget("p1", null, LONG_AGO, NOW), null);
});

test("the key changes with the session and with its project", () => {
  assert.notEqual(followKey({ id: "s", projectId: null }), followKey({ id: "s", projectId: "p1" }));
  assert.notEqual(followKey({ id: "s", projectId: "p1" }), followKey({ id: "t", projectId: "p1" }));
  assert.equal(followKey(null), null);
});
