// The person's answers from the web page, left on the coordinator's terminal as labels.
import { WEB_ANSWER_PREFIX } from "./coordinator-labels.js";

// Oldest first, as { key, line }.
export function webAnswers(labels) {
  return Object.entries(labels ?? {})
    .filter(([key, line]) => key.startsWith(WEB_ANSWER_PREFIX) && /^\d+$/.test(key.slice(WEB_ANSWER_PREFIX.length)) && line)
    .sort(([a], [b]) => (BigInt(a.slice(WEB_ANSWER_PREFIX.length)) < BigInt(b.slice(WEB_ANSWER_PREFIX.length)) ? -1 : 1))
    .map(([key, line]) => ({ key, line }));
}
