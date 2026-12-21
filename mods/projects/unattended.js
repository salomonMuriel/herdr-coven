// Agents a run starts can't wait for answers: Claude Code gets the run guard as a
// PreToolUse hook, which settles every permission question itself, and the first message
// tells the agent to decide instead of asking.
import { machineInfo } from "./machines.js";
import { isClaudeCode } from "./trust.js";

const GUARD = ".config/herdr-app/mods/projects/agent/run_guard.py";

function guarded(agent, machine, mode, extra = {}) {
  const home = machineInfo().homes?.[machine];
  if (!agent || !home || !isClaudeCode(agent)) return agent;
  const command = `python3 ${home}/${GUARD}${mode ? ` ${mode}` : ""}`;
  const settings = { hooks: { PreToolUse: [{ matcher: "*", hooks: [{ type: "command", command }] }] }, ...extra };
  return { ...agent, run: [...agent.run, "--settings", JSON.stringify(settings)] };
}

export const unattendedAgent = (agent, machine) => guarded(agent, machine, "");

// A coordinator gets the worker's refusals plus board SQL (its brief keeps it off code). Without prompt suggestions its input box is empty unless
// the person typed, so the board's messages can wait for it (coordinator-draft.js).
export const coordinatorAgent = (agent, machine) => guarded(agent, machine, "--coordinator", { promptSuggestionEnabled: false });

export const UNATTENDED_NOTE = "This is an unattended run: nobody is watching to answer questions or prompts. Don't stop to ask. Make the reasonable call, record it with hb note, and list the assumptions you made in your hb done summary. Use hb ask only when you truly can't continue (a missing credential or access), and keep going on anything else you can. A guard refuses only what can't be undone or reaches production or shared state: running a deploy (editing or testing deploy code is fine), force pushes, destructive SQL, production Neon branches, the board's containers, changes to shared config, and switching or resetting the main checkout. When it refuses something, take another route or leave it for the person and say so in hb done. Don't change code in another project's or task's folder; propose it with hb add so the coordinator makes it a task.";

export const CHECKS_NOTE = "Checks cost time, memory and tokens: be economical. While building, don't run pnpm build (or the repo's build command), the full test suite, a dev server or a browser. Run the tests for the files you changed only when you need to know something. At the end, once: the full checks (typecheck, lint, the whole suite, pnpm build or the repo's build) and /code-review <level>, with the level your task's notes name (medium when they name none); fix what it finds and rerun only what the fixes touch. For UI, one browser walk at the end, with screenshots at desktop and phone width; more visual checks are fine when a skill you're using calls for them (common in frontend design skills). Name any Docker container you start after your worktree's folder and its purpose: <worktree name>-<purpose>, like <worktree name>-postgres.";

// Added to the first message of tasks a coordinator started.
export const COORDINATED_NOTE = "The project's coordinator runs this task. Your plan approval, your hb ask questions and your hb add follow-ups go to it, and its messages to you start with [coordinator]. Check your work against the spec and acceptance criteria named above, and say how in hb done: --verified live-ui, tests, types-only or none, plus --concerns and --followups when you have them.";
