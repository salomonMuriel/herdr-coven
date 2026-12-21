// Finished work waiting for the person's accept: tasks in Review not yet accepted.
export const waitsForAccept = (task) => task.status === "review" && !task.accepted;

export const countToAccept = (tasks) => tasks.filter(waitsForAccept).length;

const waitedFrom = (task) => task.reported_at ?? task.updated ?? 0;

// Every project's, the longest waiting first.
export function waitingForYou(groups) {
  return groups.flatMap((group) => group.tasks.filter(waitsForAccept).map((task) => ({ task, group })))
    .sort((a, b) => waitedFrom(a.task) - waitedFrom(b.task));
}

// An answer belongs to one report: a new hb done offers Accept and Send back again.
export const answerKey = (task) => `${task.id}:${task.reported_at ?? 0}`;

export const firstLine = (text) => String(text ?? "").trim().split("\n", 1)[0];
