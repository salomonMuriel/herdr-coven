import { test } from "node:test";
import assert from "node:assert/strict";
import { withModel } from "../../mods/projects/run-model.js";

const claude = { key: "claude", run: ["claude", "--permission-mode", "plan"] };

test("a run's model goes on Claude Code's command line", () => {
  assert.deepEqual(withModel(claude, "opus").run, ["claude", "--permission-mode", "plan", "--model", "opus"]);
  assert.deepEqual(withModel({ run: ["/usr/local/bin/claude"] }, "sonnet").run, ["/usr/local/bin/claude", "--model", "sonnet"]);
});

test("no model, or another agent, keeps the command as it is", () => {
  assert.equal(withModel(claude, null), claude);
  assert.equal(withModel(claude, undefined), claude);
  const pi = { run: ["pi"] };
  assert.equal(withModel(pi, "opus"), pi);
});
