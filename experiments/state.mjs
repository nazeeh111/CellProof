// No holdout oracle or table is loaded here. Treat the supplied sources
// like ordinary project imports and compare full observations to the parent.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import "../studio/programs.js";
import "../studio/engine.js";
import "../studio/structured.js";
import "../studio/adapter.js";
import "../studio/trial.js";
import "../studio/causes.js";
const programs = JSON.parse(readFileSync(0, "utf8"));
const settings = { kind: "pause", job: { lot: "GRGR" } };
const parent = readFileSync("examples/independent/SortLane.st", "utf8");
const reference = await CellTrial.search(CellAdapter.setup(parent), settings);
const results = [];
for (const text of programs) {
  const trial = await CellTrial.search(CellAdapter.setup(text, reference.mapping), settings);
  assert.deepEqual({ ...trial, source: parent }, reference);
  results.push(CellCauses.transfer(trial));
}
process.stdout.write(JSON.stringify({ reference, results }));
