// hc calls for the coordinator watch. Every one has a timeout: one that hangs would hold every
// later pass, for every coordinator.
import { exec, home } from "herdr";
import { hasDraft, paintHasDraft } from "./coordinator-draft.js";

export const CALL_TIMEOUT_MS = 10000;
export const SEND_TIMEOUT_MS = 90000;

export const hcWithin = (args, timeout = CALL_TIMEOUT_MS) => exec(`${home()}/.local/bin/hc`, args, { timeout });

const FIRST_PAINT = ".config/herdr-app/mods/projects/agent/first_paint.py";

export async function screenOf(terminal) {
  const result = await hcWithin(["read", terminal, "--json"]);
  if (result.code !== 0) return "";
  try {
    return JSON.parse(result.stdout).text ?? "";
  } catch {
    return "";
  }
}

async function paintOf(terminal) {
  const result = await exec("python3", [`${home()}/${FIRST_PAINT}`, terminal], { timeout: CALL_TIMEOUT_MS });
  return result.code === 0 ? result.stdout : "";
}

// The paint is read only when the text shows something, and decides whether it was typed. A
// working screen shows no suggestion and keeps changing, so there, or without a paint, the text stands.
export async function inputHoldsDraft(terminal, working) {
  if (!hasDraft(await screenOf(terminal))) return false;
  if (working) return true;
  return paintHasDraft(await paintOf(terminal)) ?? true;
}

export async function setLabel(terminal, key, value) {
  const result = await hcWithin(["label", terminal, `${key}=${value}`]);
  if (result.code !== 0) throw new Error(result.stderr.trim() || `hc label ${terminal} failed`);
}
