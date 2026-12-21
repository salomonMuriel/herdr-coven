// Brings Claude Code back in terminals that lost it to a power cut or crash. herdr-core
// replaces a lost program with a shell and drops its argv, so this records each Claude
// terminal's launch flags in a label while it runs, and bin/herdr-resume labels the
// conversation it holds. A terminal that shows a shell with a conversation still labelled
// gets `claude --resume <id>` typed into it, once per conversation. Each window handles only
// its own machine's terminals.
import { terminals, hc } from "herdr";

const SESSION_LABEL = "herdr.claude-session";
const RESUMED_LABEL = "herdr.claude-resumed";
const ARGV_LABEL = "herdr.claude-argv";

// Flags that take a value, so the value isn't read as the first message.
const VALUE_FLAGS = new Set([
  "--settings", "--model", "--permission-mode", "--add-dir", "--append-system-prompt",
  "--system-prompt", "--mcp-config", "--allowedTools", "--allowed-tools", "--disallowedTools",
  "--disallowed-tools", "--agent", "--agents", "--fallback-model", "--plugin-dir", "--effort",
]);
const RESUME_FLAGS = new Set(["--resume", "-r", "--session-id", "--name", "-n"]);
const BARE_RESUME_FLAGS = new Set(["--continue", "-c", "--fork-session"]);

const isLocal = (terminal) => !terminal.address.includes("/");
const isClaudeArgv = (argv) => Boolean(argv?.length) && argv[0].split("/").pop() === "claude";

// The program and its flags, without the first message or an earlier resume.
export function launchFlags(argv) {
  const flags = [argv[0]];
  for (let index = 1; index < argv.length; index++) {
    const arg = argv[index];
    if (BARE_RESUME_FLAGS.has(arg)) continue;
    if (RESUME_FLAGS.has(arg)) { index++; continue; }
    if (VALUE_FLAGS.has(arg)) { flags.push(arg, argv[++index] ?? ""); continue; }
    if (arg.startsWith("-")) flags.push(arg);
  }
  return flags;
}

export function shellQuote(arg) {
  return /^[A-Za-z0-9_./:=@+-]+$/.test(arg) ? arg : `'${arg.replace(/'/g, `'\\''`)}'`;
}

export function resumeCommand(terminal) {
  const recorded = terminal.labels?.[ARGV_LABEL];
  const flags = recorded ? JSON.parse(recorded) : ["claude"];
  return [...flags, "--resume", terminal.labels[SESSION_LABEL]].map(shellQuote).join(" ");
}

export function needsArgvLabel(terminal) {
  if (!isLocal(terminal) || terminal.state !== "live" || !isClaudeArgv(terminal.argv)) return false;
  return terminal.labels?.[ARGV_LABEL] !== JSON.stringify(launchFlags(terminal.argv));
}

export function lostConversation(terminal) {
  if (!isLocal(terminal) || terminal.state !== "live" || !terminal.program?.shell) return false;
  const session = terminal.labels?.[SESSION_LABEL];
  return Boolean(session) && terminal.labels?.[RESUMED_LABEL] !== session;
}

async function label(terminal, pair) {
  const result = await hc(["label", terminal.address, pair]);
  if (result.code !== 0) throw new Error(result.stderr.trim() || `hc label ${terminal.address} failed`);
}

// The resumed label goes first, so a resume that fails isn't typed again on every pass.
async function resume(terminal) {
  await label(terminal, `${RESUMED_LABEL}=${terminal.labels[SESSION_LABEL]}`);
  const result = await hc(["send", terminal.address, resumeCommand(terminal)]);
  if (result.code !== 0) throw new Error(result.stderr.trim() || `hc send ${terminal.address} failed`);
}

export async function resumeLostSessions() {
  const all = terminals();
  for (const terminal of all.filter(needsArgvLabel)) {
    await label(terminal, `${ARGV_LABEL}=${JSON.stringify(launchFlags(terminal.argv))}`);
  }
  for (const terminal of all.filter(lostConversation)) await resume(terminal);
}
