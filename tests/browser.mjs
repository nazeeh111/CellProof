import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import "../studio/programs.js";
import "../studio/engine.js";
for (const d of CellData.incidents) {
  for (const [i, name] of ["original", "repaired"].entries()) {
    const trace = CellSim.replay(d.variants[i], d.case);
    const saved = JSON.parse(
      readFileSync(new URL("../evidence/incidents/" + d.project + "/" + name + ".json", import.meta.url)),
    );
    assert.deepEqual(trace, saved, d.project + " " + name + " diverged from native");
  }
}
assert.throws(() => CellSim.replay(0, { ...CellData.incidents[0].case, scan: 0 }));
assert.throws(() => CellSim.replay(9, CellData.incidents[0].case));
console.log("14 complete native/wasm trace comparisons passed");
