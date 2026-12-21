// In "Coordinators and my sessions" Herdr's own sounds go off (settings.json sounds.enabled)
// and this window plays them for the agents that qualify. Everything gives the person's
// setting back. localStorage is this machine's, like its settings.json.
import { agents, appHome, checking, playSound, readTextFile, settings, writeTextFile } from "herdr";
import { notifyMode, COORDINATORS } from "./notify-mode.js";
import { shouldNotify } from "./notify-rule.js";
import { sessions } from "./model.js";

const BEFORE_KEY = "notify.soundsBefore";
// The mode last applied here, so a restart doesn't undo a change the person made since.
const APPLIED_KEY = "notify.applied";
const SOUND_STATES = ["blocked", "done"];

const remembered = () => JSON.parse(localStorage.getItem(BEFORE_KEY) ?? "null");
const remember = (enabled) => localStorage.setItem(BEFORE_KEY, JSON.stringify(enabled));
const forget = () => localStorage.removeItem(BEFORE_KEY);
const appliedMode = () => localStorage.getItem(APPLIED_KEY);

export function startSounds(cx) {
  const state = { applied: appliedMode(), applying: false, error: null, statuses: null };
  cx.timer.every(1000, (cx) => {
    const mode = notifyMode();
    if (mode !== state.applied && !state.applying) cx.spawn(() => applyMode(state, mode));
    state.statuses = playChanges(state.statuses, mode);
  });
}

async function applyMode(state, mode) {
  state.applying = true;
  try {
    if (checking()) return;
    await writeSoundsSetting(mode);
    localStorage.setItem(APPLIED_KEY, mode);
    state.applied = mode;
    state.error = null;
  } catch (error) {
    const message = String(error.message ?? error);
    if (message !== state.error) console.error("Couldn't change Herdr's sounds:", message);
    state.error = message;
  } finally {
    state.applying = false;
  }
}

async function writeSoundsSetting(mode) {
  const path = `${appHome()}/settings.json`;
  const text = await readTextFile(path);
  const current = text ? JSON.parse(text) : {};
  const enabled = current.sounds?.enabled !== false;
  const before = remembered();
  if (mode === COORDINATORS) {
    // Sounds already off with nothing saved: the saved value was lost, and Herdr ships them on.
    if (before === null) remember(true);
    if (enabled) await writeEnabled(path, text, current, false);
    return;
  }
  if (before === null) return;
  if (enabled !== before) await writeEnabled(path, text, current, before);
  forget();
}

function writeEnabled(path, text, current, enabled) {
  const next = { ...current, sounds: { ...(current.sounds ?? {}), enabled } };
  return writeTextFile(path, `${JSON.stringify(next, null, 2)}\n`, text);
}

// Plays only while Herdr's own sounds are off, so a person who turned them back on hears each once.
function playsItself(mode) {
  return mode === COORDINATORS && remembered() === true && settings().sounds?.enabled === false;
}

function playChanges(previous, mode) {
  const statuses = new Map(agents().map((agent) => [agent.address, agent.status]));
  if (!previous || !playsItself(mode)) return statuses;
  const changed = [...statuses].filter(([address, status]) => SOUND_STATES.includes(status) && previous.get(address) !== status);
  if (!changed.length) return statuses;
  const all = sessions();
  const heard = changed.filter(([address]) => shouldNotify(address, all)).map(([, status]) => status);
  if (heard.includes("blocked")) playSound("blocked");
  else if (heard.includes("done")) playSound("done");
  return statuses;
}
