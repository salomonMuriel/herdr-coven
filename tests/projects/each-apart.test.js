import { test } from "node:test";
import assert from "node:assert/strict";
import { eachApart } from "../../mods/projects/each-apart.js";

test("an item that fails doesn't stop the others, and every failure is reported", async (t) => {
  t.mock.method(console, "error", () => {});
  const done = [];
  const work = async (name) => {
    if (name !== "b") throw new Error("no screen");
    done.push(name);
  };
  await assert.rejects(eachApart(["a", "b", "c"], (name) => name, work), { message: "a: no screen\nc: no screen" });
  assert.deepEqual(done, ["b"]);
});

test("nothing is thrown when every item works", async () => {
  const done = [];
  await eachApart(["a", "b"], (name) => name, async (name) => done.push(name));
  assert.deepEqual(done, ["a", "b"]);
});
