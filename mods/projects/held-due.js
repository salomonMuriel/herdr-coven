// Which held messages a session is due; pure, so tests/projects covers it.

// Mirrors HELD_PREFIX in bin/hb_workers.py.
export const HELD_PREFIX = "herdr.held.";

export const sentKey = (terminal, key) => `${terminal}:${key}`;

// Only to a live agent past its prompt: with no agent status the program has exited, and a shell
// would run the text.
const TAKES_MESSAGES = new Set(["idle", "done", "working"]);

// Oldest first. alreadySent: sentKey()s whose label may still show for a pass after its removal.
export function dueMessages(session, alreadySent = new Set()) {
  if (!session.terminal || !TAKES_MESSAGES.has(session.agentStatus)) return [];
  return Object.entries(session.labels ?? {})
    .filter(([key, text]) => key.startsWith(HELD_PREFIX) && text && !alreadySent.has(sentKey(session.terminal, key)))
    .map(([key, text]) => ({ key, text, at: Number(key.slice(HELD_PREFIX.length)) || 0 }))
    .sort((a, b) => a.at - b.at);
}
