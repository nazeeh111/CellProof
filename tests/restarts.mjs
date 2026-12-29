// Compare the standalone module against the complete original archive.
// Check row and event bytes and both retained-word and reset masks.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import "../studio/programs.js";
import "../studio/engine.js";

const path = new URL("../results/restarts/", import.meta.url);
const hash = (bytes) => createHash("sha256").update(bytes).digest("hex");
const data = CellData.restart;
const load = (path) => JSON.parse(readFileSync(path));
const head = load(new URL("summary.json", path));
const history = (trace) => [
  hash(new Int32Array(trace.rows.flat())),
  hash(new Int32Array(trace.events.flatMap(([t, code, id, v]) => [t, CellData.events.indexOf(code), id, v]))),
];
function changes(rows) {
  const points = [];
  for (let i = 0; i < rows.length; i++) if (!i || rows[i] !== rows[i - 1]) points.push([i, rows[i]]);
  return points;
}
assert.equal(data.policies.length, 8);
const example = data.examples[0];
const cold = CellSim.reboot("late", example.case, example.cut);
assert.deepEqual(cold.audit.first, { code: "A04", ms: 660 });
assert.deepEqual(cold.markers.slice(28, 32), [0, 1, 0, 1]);
assert.equal(CellSim.reboot("tray", example.case, example.cut).audit.failures, "");
assert.throws(() => CellSim.reboot("unavailable", example.case, 660));
assert.throws(() => CellSim.reboot("tray", example.case, 661));
assert.throws(() => CellSim.reboot("tray", example.case, 0));
let sameImage;
const words = new Set();
for (const item of data.proof) {
  const c = {
    ...CellData.defaults,
    lot: item.lot,
    faults: [{ kind: "pause", at: item.pause, span: 3901 - item.pause }],
  };
  const run = CellSim.reboot("tray", c, 3900);
  const image = run.trace.rows[390].slice(10, 24);
  if (!sameImage) sameImage = image;
  assert.deepEqual(image, sameImage);
  assert.deepEqual(run.trace.rows[390].slice(29, 32), item.expected);
  assert.equal(run.markers[389], item.word);
  words.add(item.word);
}
assert.equal(words.size, 12);
for (const item of data.examples) {
  const problem = CellSim.reboot(item.mode, item.case, item.cut);
  // One intentionally indistinguishable control already had its permit
  // withdrawn before the receipt. There was no earlier credit to lose.
  if (item.mode === "late" && item.cut === 580 && item.case.faults[0].at === 570) {
    assert.equal(problem.audit.failures, "", item.title);
    assert.equal(problem.trace.rows[58][31], 0);
  } else assert.ok(problem.audit.failures, item.title);
  for (const name of ["blind", "number", "tray"])
    assert.equal(CellSim.reboot(name, item.case, item.cut).audit.failures, "", item.title);
}
console.log("Restart gallery, stale sample and 12 same-image histories verified");
if (process.argv.includes("--full")) {
  let trials = 0,
    probes = 0,
    scans = 0;
  for (const panel of ["primary", "reserved"]) {
    const source = gunzipSync(readFileSync(new URL(panel + ".jsonl.gz", path)));
    assert.equal(hash(source), head[panel].raw_sha256);
    let count = 0;
    const index = load(new URL("inputs.json", path)).programs;
    const audit = gunzipSync(readFileSync(new URL(panel + ".csv.gz", path)));
    assert.equal(hash(audit), head[panel].audit_sha256);
    const [heading, ...entries] = audit.toString().trimEnd().split("\n");
    const fields = heading.split(",");
    let at = 0;
    for (const line of source.toString().trimEnd().split("\n")) {
      const e = JSON.parse(line),
        job = e.case;
      for (const { name, source: st } of data.policies) {
        if (st) assert.equal(hash(st), index[name]);
        const ref = CellSim.reboot(name, job, "probes");
        assert.deepEqual(changes(ref.masks), e.runs[name].probe);
        assert.deepEqual(changes(ref.markers), e.runs[name].reference_marks);
        assert.deepEqual(history(ref.trace), [e.baseline.rows, e.baseline.events]);
        probes += ref.masks.length - 1;
        for (const [key, cut] of [
          ["once", e.cut_ms],
          ["every", "every"],
        ]) {
          const values = entries[at++].split(",");
          assert.equal(values.length, fields.length);
          const row = Object.fromEntries(fields.map((key, i) => [key, values[i]]));
          assert.deepEqual([row.key, row.mode, row.schedule], [e.key, name, key]);
          const take = CellSim.reboot(name, job, cut),
            want = e.runs[name][key];
          assert.deepEqual(history(take.trace), [want.rows, want.events]);
          assert.deepEqual(changes(take.markers), want.marks);
          assert.equal(take.audit.failures, row.failure.replaceAll(" ", ","));
          assert.equal(take.audit.home, row.home_ms === "" ? null : +row.home_ms);
          assert.equal(take.audit.limit, +row.limit_ms);
          scans += take.trace.rows.length;
          ++trials;
        }
      }
      if (++count % 50 === 0) console.log(panel, count, "orders");
    }
    assert.equal(count, head[panel].jobs);
    assert.equal(at, entries.length);
  }
  assert.deepEqual([trials, probes, scans], [14400, 5042608, 10099616]);
  console.log(
    trials,
    "closed loops,",
    probes,
    "separate restart probes and",
    scans,
    "closed-loop scans matched",
  );
}
