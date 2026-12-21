// The previous shift's dialogue, written for the next shift to read after now.md
// (agent/last_shift.py). It is read where that shift ran; when it can't be, no file is left,
// so a shift never reads an older one's dialogue.
import { exec, readTextFile, writeTextFile } from "herdr";
import { sql } from "./db.js";
import { execTarget, machineInfo, self } from "./machines.js";
import { hqRoot, projectSlug } from "./hq.js";

const SCRIPT = ".config/herdr-app/mods/projects/agent/last_shift.py";
const CACHE = ".cache/herdr-coven/last-shift";
const TIMEOUT_MS = 30000;
const REMOVE_TIMEOUT_MS = 10000;

export const lastShiftFile = (slug) => `~/${CACHE}/${slug}.md`;

const homeOf = (machine) => machineInfo().homes?.[machine] ?? null;
const folderName = (folder) => String(folder ?? "").replace(/\/+$/, "").split("/").pop();
const cachePath = (machine, slug) => `${homeOf(machine)}/${CACHE}/${slug}.md`;

// True once the file is written on that machine. sessionId: the transcript to read, else the
// newest; since (epoch ms): when the shift was last seen, so an older transcript is never read.
export async function writeLastShift(machine, notesFolder, { sessionId = "", since = 0 } = {}) {
  const home = homeOf(machine);
  if (!home || !notesFolder) return false;
  const args = [`${home}/${SCRIPT}`, notesFolder, ...(sessionId ? [sessionId] : []), ...(since ? ["--since", String(Math.floor(since))] : [])];
  try {
    const result = await exec("python3", args, { on: execTarget(machine), timeout: TIMEOUT_MS });
    if (result.code === 0) return true;
    console.error("Couldn't write the last shift:", result.stderr.trim() || `exit ${result.code}`);
  } catch (error) {
    console.error("Couldn't write the last shift:", error);
  }
  await removeLastShift(machine, notesFolder);
  return false;
}

async function removeLastShift(machine, notesFolder) {
  const slug = folderName(notesFolder);
  if (!homeOf(machine) || !slug) return;
  try {
    await exec("rm", ["-f", cachePath(machine, slug)], { on: execTarget(machine), timeout: REMOVE_TIMEOUT_MS });
  } catch (error) {
    console.error("Couldn't remove the last shift's file:", error);
  }
}

// The project's last coordinator: its machine, and when it was last seen (started or noted).
async function previousCoordinator(projectId) {
  const rows = await sql(
    "select machine, extract(epoch from greatest(started_at, noted_at)) * 1000 as seen_at from coordinators where project_id = $1",
    [projectId],
  );
  return rows[0] ? { machine: rows[0].machine, seenAt: Number(rows[0].seen_at) || 0 } : null;
}

async function copyHere(from, slug) {
  const text = await readTextFile(cachePath(from, slug), { on: execTarget(from) });
  if (text === null) return false;
  const path = cachePath(self(), slug);
  // Cleared first: writeTextFile only creates a file when told none is there.
  const ready = await exec("sh", ["-c", 'mkdir -p "$(dirname "$1")" && rm -f "$1"', "sh", path]);
  if (ready.code !== 0) throw new Error(ready.stderr.trim() || `Couldn't prepare ${path}`);
  await writeTextFile(path, text, null);
  return true;
}

async function readOn(machine, slug, since) {
  const notes = hqRoot(machine) && `${hqRoot(machine)}/${slug}`;
  if (machine === self()) return writeLastShift(machine, notes, { since });
  try {
    return (await writeLastShift(machine, notes, { since })) && (await copyHere(machine, slug));
  } catch (error) {
    console.error("Couldn't copy the last shift:", error);
    return false;
  }
}

// Before a coordinator starts on this machine from its notes folder. Returns null when the
// dialogue was written or there was no previous shift; otherwise { machine } (null when unknown).
export async function bringLastShift(project) {
  const slug = projectSlug(project);
  let previous;
  try {
    previous = await previousCoordinator(project.id);
  } catch (error) {
    console.error("Couldn't read the last coordinator:", error);
    await removeLastShift(self(), slug);
    return { machine: null };
  }
  if (!previous) {
    await removeLastShift(self(), slug);
    return null;
  }
  if (await readOn(previous.machine, slug, previous.seenAt)) return null;
  await removeLastShift(self(), slug);
  return { machine: previous.machine };
}
