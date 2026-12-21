// The Overview's rows: one per project, with its coordinator's state, its agents, its tasks and its
// active goals. Pure, so tests/projects covers it; the caller passes who needs the person.

export const STATES = { needs: "needs you", working: "working", idle: "idle", none: "no coordinator" };
const BLOCKED_PROMPT = { plan: "Plan needs approval", question: "Has a question", permission: "Needs permission" };

export const isAgent = (s) => Boolean(s.terminal && (s.program?.agent || s.app));

// Live agents other than the coordinator.
export function agentCounts(group) {
  const counts = { working: 0, blocked: 0, idle: 0, total: 0 };
  for (const s of group.sessions) {
    if (s.coordinator || !isAgent(s)) continue;
    counts.total += 1;
    if (s.status === "working") counts.working += 1;
    else if (s.status === "blocked") counts.blocked += 1;
    else counts.idle += 1;
  }
  return counts;
}

export function coordinatorState(group, needing) {
  const c = group.coordinator;
  if (!c) return "none";
  if (needing.has(c.id)) return "needs";
  return c.status === "working" ? "working" : "idle";
}

function question(c, state) {
  if (state !== "needs") return null;
  if (c.agentStatus === "blocked") return BLOCKED_PROMPT[c.ask] ?? "Blocked on a prompt";
  return c.coordinatorAsk ?? null;
}

export function taskCounts(tasks) {
  const counts = { review: 0, doing: 0, todo: 0 };
  for (const t of tasks) if (t.status in counts) counts[t.status] += 1;
  return counts;
}

export function goalCounts(goals, tasks) {
  return goals.filter((g) => g.status === "active").map((g) => {
    const mine = tasks.filter((t) => t.goal_id === g.id);
    const done = mine.filter((t) => t.status === "done").length;
    return { id: g.id, title: g.title, open: mine.length - done, done };
  });
}

export function lastActivity(group, now) {
  if (group.sessions.some((s) => s.status === "working")) return now;
  const times = [
    ...group.tasks.flatMap((t) => [t.updated, t.reported_at]),
    ...group.sessions.flatMap((s) => [s.statusAt, s.since]),
  ].map(Number).filter((at) => Number.isFinite(at) && at > 0);
  return times.length ? Math.max(...times) : 0;
}

export function overviewRows(groups, { goals = [], coordinators = [], needing = new Set(), now = Date.now() } = {}) {
  const notes = new Map(coordinators.map((c) => [c.project_id, c.note]));
  const rows = groups.map((group) => {
    const state = coordinatorState(group, needing);
    const c = group.coordinator;
    return {
      group,
      project: group.project,
      coordinator: c,
      state,
      question: c ? question(c, state) : null,
      note: c ? notes.get(group.project.id) ?? (c.doing !== c.coordinatorAsk ? c.doing : null) : null,
      agents: agentCounts(group),
      tasks: taskCounts(group.tasks),
      goals: goalCounts(goals.filter((g) => g.project_id === group.project.id), group.tasks),
      activity: lastActivity(group, now),
    };
  });
  return rows.sort((a, b) => Number(b.state === "needs") - Number(a.state === "needs") || b.activity - a.activity);
}
