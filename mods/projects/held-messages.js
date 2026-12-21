// Messages hb tell held for an agent blocked on a prompt, kept as herdr.held.<epoch µs> labels on
// its terminal. The window of the agent's machine sends each one whole, oldest first, once the
// agent is no longer blocked, then takes its label off.
import { sessions } from "./model.js";
import { self } from "./machines.js";
import { hcWithin, SEND_TIMEOUT_MS } from "./coordinator-hc.js";
import { dueMessages, sentKey } from "./held-due.js";

// A label can outlive its removal for a pass; what was sent isn't sent again.
const sent = new Set();

async function sendHeld(session) {
  for (const { key, text } of dueMessages(session, sent)) {
    const result = await hcWithin(["send", session.terminal, text], SEND_TIMEOUT_MS);
    if (result.code !== 0) return;
    sent.add(sentKey(session.terminal, key));
    const cleared = await hcWithin(["label", session.terminal, `${key}=`]);
    if (cleared.code !== 0) console.error(`Couldn't take the held message off ${session.terminal}:`, cleared.stderr.trim());
  }
}

export async function deliverHeldMessages() {
  const machine = self();
  if (!machine) return;
  for (const session of sessions().filter((s) => s.machine === machine)) await sendHeld(session);
}
