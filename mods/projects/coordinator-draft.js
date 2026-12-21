// Whether a Claude Code screen has something typed in its input box: the rows from the last "❯"
// that follows a ─ rule, up to the next rule. No whole box reads as empty. Plain text can't tell a
// draft from the grey placeholder or prompt suggestion, so the paint decides: only text that
// isn't drawn grey counts.
import { paintRows, rowText, typedText } from "./coordinator-paint.js";

const isRule = (line) => line.trim().length > 10 && /^─+$/.test(line.trim());
const blank = (text) => text.replace(/[\s\u00a0]/g, "") === "";

function inputBox(lines) {
  let start = -1;
  for (let i = lines.length - 1; i > 0; i--) {
    if (lines[i].trimStart().startsWith("❯") && isRule(lines[i - 1])) {
      start = i;
      break;
    }
  }
  if (start < 0) return null;
  const end = lines.findIndex((line, i) => i > start && isRule(line));
  return end < 0 ? null : { start, end };
}

const boxText = (lines, { start, end }) => [lines[start].replace("❯", ""), ...lines.slice(start + 1, end)].join("");

export function hasDraft(screen) {
  const lines = (screen ?? "").split("\n");
  const box = inputBox(lines);
  return box !== null && !blank(boxText(lines, box));
}

// null when the paint shows no input box.
export function paintHasDraft(paint) {
  const rows = paintRows(paint ?? "");
  const box = inputBox(rows.map(rowText));
  if (!box) return null;
  return !blank(boxText(rows.map(typedText), box));
}
