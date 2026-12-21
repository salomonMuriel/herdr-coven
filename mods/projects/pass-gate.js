// Runs one async pass at a time. A pass that never settles (an exec that never comes back)
// holds the gate only until its deadline, so later passes aren't blocked forever.

export function passGate(deadlineMs) {
  let held = null;
  return {
    // Returns the pass's token, or null while a pass within its deadline is still running.
    // `stalled` is true when the token replaced a pass that outlived its deadline.
    enter(now = Date.now()) {
      if (held && now - held.at < deadlineMs) return null;
      const stalled = Boolean(held);
      held = { at: now, stalled };
      return held;
    },
    leave(token) {
      if (held === token) held = null;
    },
  };
}
