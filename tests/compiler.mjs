// Compare standard-block and arithmetic behavior against native MATIEC
// values, including simultaneous signal transitions and zero presets.
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
import "../studio/programs.js";
import "../studio/engine.js";
import "../studio/structured.js";
import "../studio/adapter.js";
const records = JSON.parse(readFileSync(0, "utf8"));
for (const sample of records) {
  const plc = CellAdapter.setup(sample.source, sample.map);
  assert.equal(CellAdapter.adapter(plc.block, plc.map), sample.c);
  const result = CellSim.scanTape(plc.executable(sample.scan), sample.inputs);
  for (let i = 0; i < result.length; i++)
    assert.deepEqual(result[i], sample.outputs[i], sample.name + " at step " + i);
}
console.log(records.length, "native compiler comparisons passed");
