// A task whose hb done queued a board code review waits for a verdict nothing gives any more:
// its agent stopped. Once per window start, this machine's such tasks move to Review.
import { transaction } from "./db.js";
import { requestPull } from "./store.js";
import { self } from "./machines.js";

export async function releaseStrandedReviews() {
  const machine = self();
  if (!machine) return;
  const [rows] = await transaction([[`update tasks set status = 'review', code_review_state = null, updated_at = now(),
      position = (select coalesce(max(r.position), -1) + 1 from tasks r where r.project_id = tasks.project_id and r.status = 'review')
    where machine = $1 and status = 'doing' and code_review_state in ('queued', 'running') returning id`, [machine]]], "herdr");
  if (rows.length) requestPull();
}
