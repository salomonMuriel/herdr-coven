import { test } from "node:test";
import assert from "node:assert/strict";
import { webAnswers } from "../../mods/projects/coordinator-web.js";

test("web answers come oldest first and other labels are left out", () => {
  const labels = {
    "herdr.board.web.1734400000000000010": "second",
    "herdr.board.web.999000000000000000": "first",
    "herdr.board.web.x": "not a time",
    "herdr.board.web.1734400000000000020": "",
    "herdr.coordinator": "p1",
  };
  assert.deepEqual(webAnswers(labels).map((answer) => answer.line), ["first", "second"]);
});

test("no labels, no answers", () => {
  assert.deepEqual(webAnswers(undefined), []);
});
