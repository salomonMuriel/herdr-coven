import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { registerHooks } from "node:module";

const state = new Map();
globalThis.sharedStub = state;
const HERDR = `data:text/javascript,
  export const shared = (key) => globalThis.sharedStub.get(key);
  export const setShared = (key, value) => globalThis.sharedStub.set(key, value);`;
registerHooks({
  resolve: (name, context, next) => (name === "herdr" ? { url: HERDR, shortCircuit: true } : next(name, context)),
});
const { boardMode, setBoardMode, adoptOldBoardMode } = await import("../../mods/projects/goals-mode.js");

const BLOCK_MODE = "projects.boardMode";
beforeEach(() => state.clear());

test("the board opens on Goals", () => {
  assert.equal(boardMode(), "goals");
});

test("what the board block draws leaves the Goals/Columns choice alone", () => {
  for (const shown of ["project", "today", "overview"]) {
    state.set(BLOCK_MODE, shown);
    adoptOldBoardMode();
    assert.equal(boardMode(), "goals");
    assert.equal(state.get(BLOCK_MODE), shown);
  }
  setBoardMode("columns");
  state.set(BLOCK_MODE, "project");
  assert.equal(boardMode(), "columns");
});

test("choosing Goals or Columns leaves what the board block draws alone", () => {
  state.set(BLOCK_MODE, "today");
  setBoardMode("columns");
  assert.equal(state.get(BLOCK_MODE), "today");
});

test("an old choice moves over once", () => {
  state.set(BLOCK_MODE, "columns");
  adoptOldBoardMode();
  assert.equal(boardMode(), "columns");
  assert.equal(state.get(BLOCK_MODE), "project");
  setBoardMode("goals");
  adoptOldBoardMode();
  assert.equal(boardMode(), "goals");
});
