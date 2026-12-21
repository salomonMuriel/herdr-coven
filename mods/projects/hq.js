// Project notes: the hq repo (`hq` in the board config, under the home folder; git/hq unless
// set) holds one folder per project, the home of its coordinator. Claude Code loads the
// folder's CLAUDE.md, and hq's own, on its own.
import { exec } from "herdr";
import { machineInfo, execTarget } from "./machines.js";

export const DEFAULT_HQ = "git/hq";

export const projectSlug = (project) =>
  String(project?.name ?? "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");

export function hqRoot(machine) {
  const home = machineInfo().homes?.[machine];
  return home ? `${home}/${machineInfo().hq ?? DEFAULT_HQ}` : null;
}

// The project's notes folder on that machine, made when hq is checked out there; null without hq.
export async function ensureNotesFolder(project, machine) {
  const root = hqRoot(machine);
  const slug = projectSlug(project);
  if (!root || !slug) return null;
  const folder = `${root}/${slug}`;
  const result = await exec("sh", ["-c", 'test -d "$1/.git" && mkdir -p "$2"', "sh", root, folder], { on: execTarget(machine) });
  return result.code === 0 ? folder : null;
}
