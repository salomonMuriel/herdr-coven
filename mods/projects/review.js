// Who checks a task before it counts as done (the person or nobody), and what its agent is
// told. Projects pick a mode; a task can override it, and a waiver in the person's own notes
// turns the person's review off. A project or task still set to code review gets the person's.
import { data, update } from "./store.js";

export const REVIEW_MODES = ["every", "free", "per_task"];

export const reviewModeOf = (project) => (REVIEW_MODES.includes(project?.review_mode) ? project.review_mode : "every");

const projectOf = (task) => data().projects.find((p) => p.id === task?.project_id) ?? null;

const projectDefault = (project) => reviewModeOf(project) !== "free" || project?.code_review === true;

export function needsReview(task, project = projectOf(task)) {
  if (task?.review_waived) return false;
  if (typeof task?.needs_review === "boolean") return task.needs_review;
  if (typeof task?.code_review === "boolean") return task.code_review || reviewModeOf(project) !== "free";
  return projectDefault(project);
}

// A choice that matches the project's default is stored as no override, so it follows later mode changes.
export function overrideFor(on, project) {
  return on === projectDefault(project) ? null : on;
}

export const REVIEW_KINDS = ["none", "person"];
export const REVIEW_KIND_LABEL = { none: "None", person: "Your review" };

// A project's choice is one of the kinds, or per_task, where each card picks.
export const projectKindOf = (project) => (reviewModeOf(project) === "per_task" ? "per_task" : projectDefault(project) ? "person" : "none");

export function projectReviewFields(kind) {
  if (kind === "per_task") return { review_mode: "per_task", code_review: false };
  return { review_mode: kind === "person" ? "every" : "free", code_review: false };
}

// Clears a leftover code_review too, which would otherwise outvote a choice stored as no override.
export function setNeedsReview(task, on) {
  return update("tasks", task.id, { needs_review: overrideFor(on, projectOf(task)), code_review: null });
}

const PERMISSION = /\b(just|go ahead and|feel free to|you can|you may|ok to|okay to|allowed to)\s+(\w+\s+){0,2}?(deploy|ship|release|push|merge)\b/i;
const IMPERATIVE = /^(and |then |also |please )*(deploy|ship it|release it|push (it |this )?to main|merge (it |this )?(in)?to main)\b/i;
const NO_REVIEW = /\bskip (the |my |a )?review\b|\bwithout (my|a) review\b|\bno review (needed|necessary)\b|\bno need (for me )?to review\b|\bdo(n'?t| not) need (my |a )?review\b/i;
const SPANISH = /^(y |luego |después )*(despliega|deploya|sube|publica)\b.*\b(prod|producci[oó]n|main)\b|\bsin (mi )?revisi[oó]n\b|\bno (hace falta|necesito|tengo) que revis/i;

const NEGATED = /\b(not|don'?t|do not|never|no|nunca)\b(\W+\w+){0,3}?\W+(deploy|push|ship|merge|release|despliegues|subas|publiques)\b/i;
const clauses = (sentence) => sentence.split(",").map((c) => c.trim()).filter(Boolean);
// Quoted text is an example or a mention, not an instruction.
const QUOTED = /"[^"]*"|“[^”]*”|‘[^’]*’|(^|[\s(])'.*?'(?=[\s).,:;!?]|$)/g;

function isWaiver(sentence) {
  const said = sentence.replace(QUOTED, "$1…");
  if (NO_REVIEW.test(said)) return true;
  if (NEGATED.test(said)) return false;
  return PERMISSION.test(said) || clauses(said).some((c) => IMPERATIVE.test(c) || SPANISH.test(c));
}

// The sentence in the person's instructions that waives review, if any, quoted as written.
export function findWaiver(text) {
  const sentences = String(text ?? "").split(/(?<=[.!?;])\s+|\n+/).map((s) => s.trim()).filter(Boolean);
  return sentences.find(isWaiver)?.replace(/[.;]$/, "") ?? null;
}

// An imported issue's text was written by whoever opened the issue, so it never waives review.
export function waiverFields(title, notes, issueUrl = null) {
  if (issueUrl) return { review_waived: false, waiver_quote: null };
  const quote = findWaiver(`${title}\n${notes}`);
  return { review_waived: Boolean(quote), waiver_quote: quote };
}

const GATED = "hb done moves the card to Review for me to check, so done means waiting for review, not deployed: don't deploy, push to main or run production migrations, and use hb ask if the task seems to need one of those.";
const FREE = "hb done moves the card straight to Done, so finish the whole job within this task: merge your branch into main and push it. Don't run a deploy unless I ask you to (working on deploy code is fine); I deploy from main.";

function modeLine(task, project) {
  if (task.review_waived) return `Review: waived for this task ("${task.waiver_quote}").`;
  const mode = reviewModeOf(project);
  if (typeof task.needs_review === "boolean" || mode === "per_task" || typeof task.code_review === "boolean") return `Review: ${needsReview(task, project) ? "I review this task" : "off for this task"}.`;
  return projectDefault(project) ? "Review: I review every task on this project." : "Review: free reign on this project, no review from me.";
}

// The first message's last lines: the mode, and what hb done means under it.
export function reviewNote(task, project = projectOf(task)) {
  return `${modeLine(task, project)} ${needsReview(task, project) ? GATED : FREE} Stop after hb done.`;
}
