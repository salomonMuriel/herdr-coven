// The model a run starts Claude Code on (`--model`), for that session only: unlike /model, the
// flag doesn't change the machine's default. Pure, so tests/projects covers it.

const isClaude = (command) => /(^|\/)claude$/.test(command ?? "");

export function withModel(agent, model) {
  if (!model || !isClaude(agent?.run?.[0])) return agent;
  return { ...agent, run: [...agent.run, "--model", model] };
}
