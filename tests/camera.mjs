import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createHash } from "node:crypto";
import "../studio/programs.js";
import "../studio/engine.js";
import "../studio/camera.js";

const load = (name) => readFileSync(new URL("../" + name, import.meta.url), "utf8");
const basic = CellCamera.compare({ design: "restart", line: -1, condition: "pulse" });
if (process.argv[2] === "--export") {
  process.stdout.write(JSON.stringify(basic.doc, null, 2) + "\n");
  process.exit(0);
}
for (const design of ["restart", "edge"]) {
  const pulse = CellCamera.compare({ design, line: -1, condition: "pulse" });
  assert.equal(CellCamera.alternative(pulse, "two").first, null);
  assert.equal(CellCamera.alternative(pulse, "timed").first, 300);
  assert.deepEqual(CellCamera.images(pulse.traces.two)[0].scans, [280, 285]);
  for (const [rule, file] of [
    ["immediate", "original"],
    ["timed", "repaired"],
  ]) {
    assert.deepEqual(
      pulse.traces[rule],
      JSON.parse(load("results/inspection/demo/" + design + "/" + file + ".json")),
    );
  }
  const limit = CellCamera.compare({ design, line: -2, condition: "held" });
  assert.equal(limit.doc.runs.short.picked, 329);
  assert.equal(limit.doc.runs.short.wrong, 1);
  assert.equal(limit.doc.runs.timed.wrong, 0);
  assert.deepEqual(CellCamera.restore(pulse.doc), pulse.doc);
  const bad = structuredClone(pulse.doc);
  bad.runs.timed.commands[0][2] ^= 1;
  assert.throws(() => CellCamera.restore(bad));
  assert.throws(() => CellCamera.restore({ ...pulse.doc, design: "another" }));
  for (const line of [-1, 87]) {
    const secret = CellCamera.compare({ design, line, condition: "persistent" });
    for (const key of Object.keys(secret.doc.runs)) {
      assert(secret.doc.runs[key].wrong > 0);
      assert.equal(CellCamera.alternative(secret, key).first, null);
    }
  }
}
assert.throws(() => CellSim.camera(1, CellData.defaults, -1, 8));
assert.throws(() => CellSim.camera(1, CellData.defaults, 4910, 100));
assert.throws(() => CellSim.camera(1, CellData.defaults, 0, 2 ** 32));
assert.deepEqual(basic.doc, JSON.parse(load("examples/cellproof-camera.json")));
console.log("Both sensor ambiguities, endpoint, persistent controls and export tested");
if (process.argv[2] === "--full") {
  function hash(rows) {
    const bytes = new Int32Array(rows.flat());
    return createHash("sha256").update(bytes).digest("hex");
  }
  const codes = CellData.events;
  const records = load("results/inspection/audit.csv").trim().split("\n").slice(1);
  // The only quoted column is the comma-delimited list of failed requirements.
  const byKey = new Map();
  for (const row of records) {
    const fields = row.replace(/"([^"]*)"/g, (_, s) => s.replaceAll(",", " ")).split(",");
    assert.equal(fields.length, 24);
    const [scan, load, law, design, cond, rule] = fields;
    const line = 4 * (+scan - 4) + 2 * load + +law;
    byKey.set([line, design, cond, rule].join("|"), fields);
  }
  assert.equal(byKey.size, 3520);
  for (let line = 0; line < 88; line++)
    for (const design of ["restart", "edge"])
      for (const condition of ["clean", "pulse", "burst", "drop", "held"]) {
        const result = CellCamera.compare({ design, line, condition });
        for (const [rule, trace] of Object.entries(result.traces)) {
          const key = [line, design, condition, rule].join("|");
          const fields = byKey.get(key);
          assert(fields, key);
          assert.equal(result.doc.runs[rule].wait, +fields[6], key);
          assert.equal(result.doc.at, +fields[7], key);
          assert.equal(result.doc.runs[rule].failures, fields[11].replaceAll(" ", ","), key);
          assert.equal(result.doc.runs[rule].home, +fields[14], key);
          assert.equal(result.doc.runs[rule].limit, +fields[15], key);
          assert.equal(hash(trace.rows), fields.at(-2), key);
          assert.equal(
            hash(trace.events.map(([ms, code, id, value]) => [ms, codes.indexOf(code), id, value])),
            fields.at(-1),
            key,
          );
          byKey.delete(key);
        }
      }
  assert.equal(byKey.size, 0);
  console.log("Every scan and event in 3,520 WebAssembly inspection trials matched native evidence");
}
