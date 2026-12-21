import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { hasDraft, paintHasDraft } from "../../mods/projects/coordinator-draft.js";
import { paintRows, rowText, typedText } from "../../mods/projects/coordinator-paint.js";

// Captured from a live Claude Code terminal: hc read --json's text, and first_paint.py's paint.
const screen = (name) => readFileSync(new URL(`./screens/${name}.txt`, import.meta.url), "utf8");
const paint = (name) => readFileSync(new URL(`./screens/${name}.ansi`, import.meta.url), "utf8");

test("an empty input box holds no draft", () => {
  assert.equal(hasDraft(screen("empty")), false);
  assert.equal(paintHasDraft(paint("empty")), false);
});

test("grey placeholder text reads as a draft in plain text, but not in the paint", () => {
  assert.equal(hasDraft(screen("placeholder")), true);
  assert.equal(paintHasDraft(paint("placeholder")), false);
});

test("text the person typed is a draft in both", () => {
  assert.equal(hasDraft(screen("typed")), true);
  assert.equal(paintHasDraft(paint("typed")), true);
});

test("a paint without an input box leaves the decision to the text", () => {
  assert.equal(paintHasDraft(""), null);
  assert.equal(paintHasDraft("\x1b]10;?\x1b\\\x1b[c"), null);
});

const RULE = "─".repeat(20);
const box = (input) => `\x1b[2J\x1b[1;1H${RULE}\r\n${input}\r\n${RULE}\r\n`;

test("a dim suggestion after typed text still counts the typed part", () => {
  assert.equal(paintHasDraft(box("❯\xa0fix \x1b[2mthe tests\x1b[0m")), true);
  assert.equal(paintHasDraft(box("❯\xa0\x1b[2mfix the tests\x1b[22m  ")), false);
});

test("dim ends at a reset, and color parameters aren't read as dim", () => {
  assert.equal(paintHasDraft(box("❯\xa0\x1b[2mgrey\x1b[m typed")), true);
  assert.equal(paintHasDraft(box("❯\xa0\x1b[38;2;2;2;2mtyped")), true);
  assert.equal(paintHasDraft(box("❯\xa0\x1b[2mgrey\x1b[0;38:2::255:120:80mtyped")), true);
});

test("a grey foreground counts as untyped, a colored one as typed", () => {
  assert.equal(paintHasDraft(box("❯\xa0\x1b[38;2;153;153;153mfix the tests")), false);
  assert.equal(paintHasDraft(box("❯\xa0\x1b[38:2::153:153:153mfix the tests")), false);
  assert.equal(paintHasDraft(box("❯\xa0\x1b[38;5;244mfix the tests")), false);
  assert.equal(paintHasDraft(box("❯\xa0\x1b[90mfix the tests")), false);
  assert.equal(paintHasDraft(box("❯\xa0\x1b[38;5;244mgrey\x1b[39m typed")), true);
  assert.equal(paintHasDraft(box("❯\xa0\x1b[38;2;177;185;249m/review")), true);
});

test("repeats and cursor moves land in the right cells", () => {
  const rows = paintRows("ab\x1b[3b\x1b[3;2Hx\r\x1b[By");
  assert.equal(rowText(rows[0]), "abbbb");
  assert.equal(rowText(rows[2]), " x");
  assert.equal(rowText(rows[3]), "y");
  assert.equal(typedText(paintRows("\x1b[2mab\x1b[0mc")[0]), "  c");
  assert.equal(rowText(paintRows("abcd\x1b[3G\x1b[K")[0]), "ab");
  assert.equal(rowText(paintRows("abcd\x1b[2K")[0]), "");
});

test("rows the cursor skipped read as blank lines", () => {
  const skipping = (input) => `\x1b[2J\x1b[1;1Hhello\x1b[6;1H${RULE}\r\n${input}\r\n\x1b[2B${RULE}\x1b[3Bfooter`;
  const rows = paintRows(skipping("❯"));
  assert.deepEqual(Array.from(rows, rowText).slice(0, 6), ["hello", "", "", "", "", RULE]);
  assert.equal(Object.keys(rows).length, rows.length);
  assert.equal(paintHasDraft(skipping("❯\xa0")), false);
  assert.equal(paintHasDraft(skipping("❯\xa0typed")), true);
  assert.equal(paintHasDraft("\x1b[5;1Hno box here"), null);
});
