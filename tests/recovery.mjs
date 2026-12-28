// Independent construction of the six-pause schedules in the WebAssembly backend.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import "../studio/programs.js";
import "../studio/engine.js";

const dir = new URL("../results/recovery/", import.meta.url);
const stored = JSON.parse(readFileSync(new URL("summary.json", dir)));
const table = readFileSync(new URL("jobs.csv", dir));
const hash = (bytes) => createHash("sha256").update(bytes).digest("hex");
assert.equal(hash(table), stored.jobs_sha256);
const [head, ...lines] = table.toString().trimEnd().split("\n");
const fields = head.split(",");
const schedules = new Map(),
  covered = new Set();
for (const design of ["restart", "edge"]) {
  const program = CellData.incidents.find((item) => item.project === design).variants[0];
  for (const alt of [0, 1]) {
    for (const window of ["carry", "receipt"]) {
      const c = CellSim.interrupted(program, window, alt);
      const key = design + "/" + alt + "/" + window;
      assert.deepEqual(c, stored.schedules[key].template);
      schedules.set(key, c);
      schedules.set(design + "/" + alt + "/control", { ...c, faults: c.faults.slice(0, 2) });
    }
  }
}
assert.throws(() => CellSim.interrupted(0, "bad", 0));
assert.equal(lines.length, 1512);
const small = JSON.parse(readFileSync(new URL("../examples/receipt-reset.json", import.meta.url)));
const demo = CellSim.replay(CellData.incidents[0].variants[0], { ...CellData.defaults, ...small });
assert.deepEqual(CellSim.review(demo).first, { code: "A04", ms: 1230 });
assert.deepEqual(
  demo.rows.slice(122, 125).map((r) => r[31]),
  [1, 0, 2],
);
let scans = 0,
  mismatches = 0;
for (const line of lines) {
  // The table has only numeric columns, fixed identifiers and space-separated lists.
  const parts = line.split(",");
  assert.equal(parts.length, fields.length);
  const row = Object.fromEntries(fields.map((k, i) => [k, parts[i]]));
  const key = row.design + "/" + row.alternate + "/" + row.window;
  const base = schedules.get(key);
  assert.match(row.lot, /^[GR]{1,6}$/);
  const job = { ...base, lot: row.lot, faults: base.faults.slice(0, 2 + row.lot.length) };
  assert.equal(
    job.faults
      .slice(2)
      .map((f) => f.at)
      .join(" "),
    row.pause_ms,
  );
  covered.add(key + "/" + row.lot);
  const programs = CellData.incidents.find((item) => item.project === row.design).variants;
  for (const [i, program] of programs.entries()) {
    const t = CellSim.replay(program, job),
      result = CellSim.review(t);
    assert.equal(result.failures, i ? "" : row.original_rules.replaceAll(" ", ","));
    assert.equal(result.home, +row.home_ms);
    assert.equal(result.limit, +row.limit_ms);
    assert.equal(t.rows.length, +row.scans_each);
    assert.equal(hash(new Int32Array(t.rows.flat())), i ? row.edited_rows_sha256 : row.original_rows_sha256);
    const events = t.events.flatMap(([ms, k, id, v]) => [ms, CellData.events.indexOf(k), id, v]);
    assert.equal(hash(new Int32Array(events)), row.events_sha256);
    if (!i && result.failures) {
      assert.deepEqual(result.first, { code: "A04", ms: +row.first_credit_error_ms });
      if (+row.final_totals_match) mismatches++;
    }
    scans += t.rows.length;
  }
}
assert.equal(covered.size, 12 * 126);
assert.equal(scans, 2 * stored.scans_each_side);
assert.equal(mismatches, 248);
console.log(
  covered.size,
  "recovery pairs,",
  scans,
  "scans matched,",
  mismatches,
  "failures despite matching totals",
);
