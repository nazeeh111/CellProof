/* Negative controls for the self-contained test. Use only the local fixtures. */
import assert from "node:assert/strict";
import { readFileSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
import "../studio/programs.js";
import "../studio/engine.js";
import "../studio/structured.js";
import "../studio/adapter.js";
import "../studio/trial.js";
import "../studio/return.js";

const read = (f) => readFileSync(f, "utf8");
const path = "evidence/imported/ParcelStation/";
const doc = JSON.parse(read(path + "record.json"));
const proposed = read(path + "proposed.st");
const append = (code) => proposed.replace("END_FUNCTION_BLOCK", code + "\nEND_FUNCTION_BLOCK");
const controls = {
  unchanged: doc.source,
  stopped: append("BeltRun := FALSE;\nGripRequest := FALSE;\nAxisEnable := FALSE;"),
  memorized: doc.source.replace("IF Resuming THEN", "IF Resuming AND (ReleaseNo <> 2) THEN"),
  fifth: append("IF ReleaseNo > 4 THEN LastPosted := 1; END_IF;"),
  proposed,
};
const tests = {};
for (const [name, source] of Object.entries(controls)) {
  const r = CellTrial.verify(doc, source);
  const v = r.tests[1];
  const fifth = CellTrial.evaluate(CellAdapter.setup(source, doc.mapping), {
    ...CellData.defaults,
    lot: "GGGGG",
  });
  tests[name] = {
    source_sha256: createHash("sha256").update(source).digest("hex"),
    incident: v.passed,
    motion: r.motion,
    passed: r.passed,
    tests: r.total,
    initial_acceptance: !!(v.passed && r.motion && r.changed.length && r.passed === r.total),
    longer_job: fifth.pass,
    first_alarm: fifth.audit.first,
  };
  console.log(name, tests[name], r.accepted);
  if (name === "fifth") assert(tests[name].initial_acceptance && !tests[name].longer_job);
  if (name === "memorized") assert(v.passed && !r.accepted);
  if (name === "stopped") assert(!r.motion && !r.accepted);
  assert.equal(r.accepted, name === "proposed");
  if (name === "fifth") {
    assert.equal(r.orders.passed, 120);
    assert.equal(r.orders.first.job.lot, "GGGGG");
  }
  if (name === "proposed") assert.equal(r.orders.passed, 504);
}
const data = JSON.stringify(tests, null, 2) + "\n";
if (process.argv[2]) writeFileSync(process.argv[2], data);
else assert.equal(data, read("results/imported/controls.json"));
