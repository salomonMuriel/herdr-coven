// The tool call a blocked worker waits on, read from its session log on its own machine
// (agent/pending_call.py), so the coordinator's message shows the prompt a queued message or a
// long dialog can hide on screen. Read once per blocked stretch.
import { exec } from "herdr";
import { execTarget, machineInfo } from "./machines.js";

const SCRIPT = ".config/herdr-app/mods/projects/agent/pending_call.py";
const TIMEOUT_MS = 20000;
const NOTHING_PENDING = 3;
const KEPT = 50;
const calls = new Map();

async function readCall({ machine, cwd, sessionId }) {
  const home = machineInfo().homes?.[machine];
  if (!home || !cwd || !sessionId) return "Its session log couldn't be found, so the call isn't shown.";
  try {
    const result = await exec("python3", [`${home}/${SCRIPT}`, cwd, sessionId], { on: execTarget(machine), timeout: TIMEOUT_MS });
    if (result.code === 0) return `The call it waits on, from its session log:\n${result.stdout.trimEnd()}`;
    if (result.code === NOTHING_PENDING) return "Its session log shows no call waiting, so the prompt is something else.";
    console.error("Couldn't read the pending call:", result.stderr.trim() || `exit ${result.code}`);
  } catch (error) {
    console.error("Couldn't read the pending call:", error);
  }
  return "Its session log couldn't be read, so the call isn't shown.";
}

export async function withPendingCalls(items) {
  const out = [];
  for (const item of items) {
    if (!item.call) {
      out.push(item);
      continue;
    }
    if (!calls.has(item.key)) calls.set(item.key, await readCall(item.call));
    out.push({ ...item, detail: calls.get(item.key) });
  }
  for (const key of [...calls.keys()].slice(0, Math.max(0, calls.size - KEPT))) calls.delete(key);
  return out;
}
