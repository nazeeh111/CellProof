import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import "../studio/programs.js";
import "../studio/engine.js";
import "../studio/timing.js";
const cases = CellData.incidents;
function restart() {
  const p = CellLab.prepare(cases[0], cases[0].case);
  const sample = CellLab.compare(p, { ...p.source, mismatch: 1, faults: [] });
  assert.deepEqual(
    Object.values(sample.runs).map((r) => r.onset),
    [1000, 1090, 1130],
  );
  assert.equal(sample.runs.milestone.observed, 1100);
  assert.equal(CellLab.category(sample), "milestone");
  return sample;
}
if (process.argv[2] === "--export") {
  process.stdout.write(JSON.stringify(restart(), null, 2) + "\n");
} else {
  const example = restart();
  const path = new URL("../examples/cellproof-restart-timing.json", import.meta.url);
  assert.deepEqual(example, JSON.parse(readFileSync(path)));
  const source = CellData.incidents[0];
  const rule = example.runs.milestone.rule;
  const target = { ...CellData.defaults, lot: "G" };
  const miss = CellSim.observe(0, target, rule);
  assert.equal(miss.onset, null);
  assert.equal(miss.observed, null);
  assert.deepEqual(miss.trace, CellSim.replay(0, target));
  assert.throws(() => CellSim.observe(0, target, { ...rule, delay: 0 }));
  assert.throws(() => CellSim.replay(2 ** 32, target));
  assert.throws(() => CellSim.observe(0, { ...target, faults: Array(8).fill(source.case.faults[0]) }, rule));
  let total = 0;
  for (const item of cases) {
    const plan = CellLab.prepare(item, item.case);
    for (const rule of Object.values(plan.rules)) {
      const baseline = CellSim.observe(item.variants[0], { ...item.case, faults: [] }, rule);
      assert.deepEqual(baseline.trace, CellSim.replay(item.variants[0], item.case));
      for (const mismatch of [0, 1])
        for (const scan of [4, 9, 17, 25])
          for (const program of item.variants) {
            const c = { ...item.case, scan, mismatch, faults: [{ kind: "pause", at: 0, span: 101 }] };
            const run = CellSim.observe(program, c, rule);
            assert.deepEqual(run.trace, CellSim.replay(program, run.trace.case));
            const compact = CellSim.probe(program, c, rule);
            assert.deepEqual(compact, {
              onset: run.onset,
              observed: run.observed,
              code: run.code,
              audit: run.audit,
            });
            total++;
          }
    }
  }
  console.log(total, "reactive WebAssembly runs match their immutable schedules");
}
