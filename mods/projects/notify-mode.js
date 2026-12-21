// "Notify me for", stored on the board (schema/0022) so both windows and the hub follow it.
// A missing table or row means everything.
import { shared, setShared, notify } from "herdr";
import { sql, transaction } from "./db.js";

const MODE_KEY = "projects.notify";
const WRITE_KEY = "projects.notifyWrite";
export const EVERYTHING = "everything";
export const COORDINATORS = "coordinators";
export const NOTIFY_LABEL = { [EVERYTHING]: "Everything", [COORDINATORS]: "Coordinators and my sessions" };

const known = (mode) => (mode === COORDINATORS ? COORDINATORS : EVERYTHING);
const MISSING_TABLE = /relation "settings" does not exist/;

export const notifyMode = () => known(shared(MODE_KEY));

// A read that began before the last click (or while it is still being written) is older than it.
const writeState = () => shared(WRITE_KEY) ?? { at: 0, pending: false };
const overtaken = (askedAt) => writeState().pending || writeState().at >= askedAt;

// Its own request, outside the pull's transaction, so a board without the table still pulls.
// Other errors keep the last mode, so a blip doesn't turn every sound back on.
export async function refreshNotifyMode() {
  const askedAt = Date.now();
  let mode;
  try {
    const [row] = await sql("select value #>> '{}' as mode from settings where key = 'notify'");
    mode = known(row?.mode);
  } catch (error) {
    if (!MISSING_TABLE.test(String(error.message ?? error))) return;
    mode = EVERYTHING;
  }
  if (!overtaken(askedAt)) setShared(MODE_KEY, mode);
}

export async function setNotifyMode(mode) {
  const before = notifyMode();
  setShared(MODE_KEY, known(mode));
  setShared(WRITE_KEY, { at: Date.now(), pending: true });
  try {
    await transaction([[
      "insert into settings (key, value, updated_at) values ('notify', $1, now()) on conflict (key) do update set value = excluded.value, updated_at = now()",
      [JSON.stringify(known(mode))],
    ]], "person");
  } catch (error) {
    setShared(MODE_KEY, before);
    notify({ title: "Couldn't change notifications", body: String(error.message ?? error), level: "error" });
  } finally {
    setShared(WRITE_KEY, { at: Date.now(), pending: false });
  }
}
