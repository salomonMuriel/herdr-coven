// What the board tells a coordinator once, as it happens: a worker finished and its task is Done,
// proposes follow-up work, or the person typed to it. Each moment has a key, so it is told once.
// What stays open until dealt with (asks, plans, blocks, Review) is in coordinator-items.js.
const REMEMBERED = 400;
// Mirrors PROPOSAL_PREFIX in bin/hb_workers.py: hb add in a coordinated task saves this note.
export const PROPOSAL_PREFIX = "Proposes follow-up: ";
// bin/herdr-ask keeps the person's last prompts to a coordinated worker here, as JSON.
export const SAID_LABEL = "herdr.person.said";

export const taskName = (task) => `${task.title} (${task.id})`;

function doneMoments(task) {
  if (task.report_kind !== "done" || task.status !== "done") return [];
  const report = task.report ? `: ${task.report}` : ".";
  return [[`done:${task.id}:${task.reported_at ?? 0}`, `${taskName(task)} finished and is Done${report}`]];
}

export function saidEntries(raw) {
  try {
    const entries = JSON.parse(raw || "[]");
    return Array.isArray(entries) ? entries : [];
  } catch {
    return [];
  }
}

function saidMoments(s) {
  return saidEntries(s.labels?.[SAID_LABEL])
    .filter((entry) => entry?.at && entry.text)
    .map((entry) => [`said:${s.terminal}:${entry.at}`, `The person told the agent in ${s.terminal} (${taskName(s.task)}) directly: ${entry.text}`]);
}

function proposalMoments(proposals, projectId) {
  return (proposals ?? [])
    .filter((p) => p.project_id === projectId && p.text?.startsWith(PROPOSAL_PREFIX))
    .map((p) => [`propose:${p.id}`, `${p.title} (${p.task_id}) proposes follow-up work: ${p.text.slice(PROPOSAL_PREFIX.length)}`]);
}

// Every moment in the project now, as [key, line].
export function momentsOf(projectId, tasks, sessions, proposals = []) {
  const moments = tasks.filter((t) => t.project_id === projectId).flatMap(doneMoments);
  for (const s of sessions) {
    if (s.coordinated && s.task?.project_id === projectId && s.terminal) moments.push(...saidMoments(s));
  }
  return [...moments, ...proposalMoments(proposals, projectId)];
}

// The lines for moments not seen before, and the keys to remember. With nothing remembered
// yet, what already happened counts as seen, so a new coordinator or a restarted window
// doesn't replay history. Keys stay remembered after their moment passes, so a session that
// briefly drops out of the list isn't told twice.
export function newMoments(moments, seen) {
  const keys = moments.map(([key]) => key);
  const known = new Set(seen ?? keys);
  const present = new Set(keys);
  const passed = (seen ?? []).filter((key) => !present.has(key)).slice(-REMEMBERED);
  return { lines: moments.filter(([key]) => !known.has(key)).map(([, line]) => line), seen: [...passed, ...keys] };
}
