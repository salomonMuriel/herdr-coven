// Checks every machine's Claude login when the window starts and once a day after, and
// toasts once a day per machine when it ends within WARN_DAYS or has ended. The hub pushes
// the same alert to the phone (hub/src/herdr_hub/login_expiry.py).
import { exec, notify } from "herdr";
import { execTarget, machineInfo, machineLabel } from "./machines.js";
import { isExpiring, localDate, loginAlert, loginExpiry } from "./login-expiry.js";

const ALERTED_KEY = "login.alerted";
const TICK_MS = 60000;
const RETRY_MS = 60 * 60 * 1000;
const TIMEOUT_MS = 30000;
const STATUS = 'PATH="$HOME/.local/bin:$PATH" claude auth status --json';

const alerted = () => JSON.parse(localStorage.getItem(ALERTED_KEY) ?? "{}");
const remember = (machine, day) => localStorage.setItem(ALERTED_KEY, JSON.stringify({ ...alerted(), [machine]: day }));

// The tick is cheap: a machine is read once it is known (the leader's first refresh), then
// once a day after it answers, and one that didn't answer is tried again after RETRY_MS.
export function startLoginAlerts(cx) {
  const machines = {};
  let checking = false;
  cx.timer.every(TICK_MS, (cx) => {
    if (checking) return;
    checking = true;
    cx.spawn(async () => {
      try { await checkMachines(machines); } finally { checking = false; }
    });
  });
}

async function checkMachines(machines) {
  const today = localDate(Date.now());
  for (const machine of machineInfo().names) {
    const seen = machines[machine] ?? (machines[machine] = { checkedOn: null, triedAt: 0 });
    if (seen.checkedOn === today || Date.now() - seen.triedAt < RETRY_MS) continue;
    seen.triedAt = Date.now();
    const expiresAt = await readExpiry(machine);
    if (expiresAt === undefined) continue;
    seen.checkedOn = today;
    if (expiresAt === null || !isExpiring(expiresAt, Date.now()) || alerted()[machine] === today) continue;
    notify(loginAlert(machineLabel(machine), expiresAt, Date.now()));
    remember(machine, today);
  }
}

// undefined when the machine didn't answer; null when it answered without a login limit.
async function readExpiry(machine) {
  try {
    const result = await exec("sh", ["-c", STATUS], { on: execTarget(machine), timeout: TIMEOUT_MS });
    const expiresAt = loginExpiry(result.stdout);
    return expiresAt === null && result.code !== 0 ? undefined : expiresAt;
  } catch {
    return undefined;
  }
}
