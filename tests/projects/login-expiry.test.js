import { test } from "node:test";
import assert from "node:assert/strict";
import { isExpiring, loginAlert, loginExpiry } from "../../mods/projects/login-expiry.js";

const DAY = 24 * 60 * 60 * 1000;
const NOW = Date.parse("2026-12-17T15:00:00Z");
const status = (loginExpiresAt) => JSON.stringify({ loggedIn: true, authMethod: "claude.ai", loginExpiresAt });

test("reads loginExpiresAt from claude auth status", () => {
  assert.equal(loginExpiry(status("2026-12-03T20:54:08.710Z")), Date.parse("2026-12-03T20:54:08.710Z"));
});

test("no limit when logged out, another auth method, or not JSON", () => {
  assert.equal(loginExpiry(JSON.stringify({ loggedIn: false })), null);
  assert.equal(loginExpiry(JSON.stringify({ loggedIn: true, authMethod: "oauth_token" })), null);
  assert.equal(loginExpiry("command not found"), null);
  assert.equal(loginExpiry(""), null);
});

test("alerts at 3 days or less, and past the limit", () => {
  assert.equal(isExpiring(NOW + 3 * DAY, NOW), true);
  assert.equal(isExpiring(NOW + DAY, NOW), true);
  assert.equal(isExpiring(Date.parse("2026-12-03T20:54:08Z"), NOW), true);
  assert.equal(isExpiring(NOW + 3 * DAY + 60000, NOW), false);
  assert.equal(isExpiring(Date.parse("2027-01-14T20:21:14Z"), NOW), false);
});

test("the alert names the machine, the date and the command", () => {
  const ended = loginAlert("laptop", Date.parse("2026-12-03T20:54:08Z"), NOW);
  assert.match(ended.title, /^Claude login on laptop ended 2026-12-0[34]$/);
  assert.equal(ended.body, "Run claude auth login on laptop.");
  assert.equal(ended.level, "error");
  const soon = loginAlert("desk", NOW + 2 * DAY, NOW);
  assert.equal(soon.title, "Claude login on desk ends 2026-12-19");
  assert.equal(soon.level, "warning");
});
