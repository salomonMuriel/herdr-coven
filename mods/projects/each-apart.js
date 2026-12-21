// Runs work on every item in turn. An item that throws doesn't stop the ones after it; the
// failures are thrown together at the end, each under its item's name.
export async function eachApart(items, nameOf, work) {
  const failures = [];
  for (const item of items) {
    try {
      await work(item);
    } catch (error) {
      console.error(`${nameOf(item)}:`, error);
      failures.push(`${nameOf(item)}: ${error?.message ?? error}`);
    }
  }
  if (failures.length) throw new Error(failures.join("\n"));
}
