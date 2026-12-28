/* Replay every alternate target through the same WebAssembly and JS that the
   operator uses. The parent compares these locally derived fields to the
   independent native audit by key, without trusting the browser verdict. */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import "../studio/programs.js";
import "../studio/engine.js";
import "../studio/timing.js";

function read(name) {
  return JSON.parse(gunzipSync(readFileSync("results/retime/" + name + ".json.gz")));
}
for (const item of CellData.incidents) {
  const records = CellData.comparisons.cases[item.project] || [];
  for (let i = 0; i < records.length; i++) {
    const { plan, target } = CellLab.fromStudy(item, i);
    const doc = CellLab.compare(plan, target);
    const restored = CellLab.restore(item, JSON.parse(JSON.stringify(doc)));
    assert.deepEqual(restored, { plan, target });
  }
}
for (let seed = 1200; seed < 1224; seed++) {
  const fixed = read("source/" + seed),
    runs = read("live/" + seed);
  assert.equal(fixed.seed, seed);
  assert.equal(runs.seed, seed);
  for (const record of fixed.entries) {
    const item = CellData.incidents.find((x) => x.project === record.project);
    const source = { ...fixed.nominal, faults: [record.disturbance] };
    const plan = CellLab.prepare(item, source);
    assert.deepEqual(plan.rules, record.rules);
    assert.equal(plan.signature, record.signature);
    for (const [name, target] of Object.entries(runs.targets)) {
      const doc = CellLab.compare(plan, target);
      for (const [mode, row] of Object.entries(doc.runs)) {
        const output = [
          record.id,
          name,
          mode,
          row.observed,
          row.onset,
          row.edited_onset,
          doc.control_failures,
          row.original || "",
          row.original_failures,
          row.edited_failures,
          +(CellLab.state(doc, mode) === "Repeated"),
          row.ledger_history,
        ];
        process.stdout.write(JSON.stringify(output) + "\n");
      }
    }
  }
}
