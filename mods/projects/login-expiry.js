// When a machine's claude.ai login runs out, from `claude auth status --json`. `loggedIn`
// stays true past the limit, so only `loginExpiresAt` tells.
export const WARN_DAYS = 3;
const DAY_MS = 24 * 60 * 60 * 1000;

const pad = (value) => String(value).padStart(2, "0");

export const localDate = (at) => {
  const date = new Date(at);
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
};

// The expiry in epoch ms, or null when the output has none (logged out, another auth method).
export function loginExpiry(stdout) {
  try {
    const expiresAt = Date.parse(JSON.parse(stdout)?.loginExpiresAt);
    return Number.isNaN(expiresAt) ? null : expiresAt;
  } catch {
    return null;
  }
}

export const isExpiring = (expiresAt, now) => expiresAt - now <= WARN_DAYS * DAY_MS;

export function loginAlert(machine, expiresAt, now) {
  const ended = expiresAt <= now;
  return {
    title: `Claude login on ${machine} ${ended ? "ended" : "ends"} ${localDate(expiresAt)}`,
    body: `Run claude auth login on ${machine}.`,
    level: ended ? "error" : "warning",
  };
}
