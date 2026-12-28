import assert from "node:assert/strict";
import { gunzipSync } from "node:zlib";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import "../studio/programs.js";
import "../studio/assembly.js";
import "../studio/engine.js";
import "../studio/scene.js";

const directions = CellData.incidents.find((p) => p.project === "restart");
const moduleId = directions.variants[1];
const hash = (bytes) => createHash("sha256").update(bytes).digest("hex");
const folder = new URL("../results/motion/", import.meta.url);
const info = JSON.parse(readFileSync(new URL("summary.json", folder)));
const raw = gunzipSync(readFileSync(new URL("grid.csv.gz", folder)));
assert.equal(hash(raw), info.grid_sha256);
assert.deepEqual(info.axes, CellData.axes);

const measure = (c) => {
  const trace = CellSim.replay(moduleId, c);
  const plan = CellSim.pathLimits(c);
  let last = null,
    y = 0,
    z = 0;
  for (const r of trace.rows) {
    const pose = Twin.trajectory(r, trace.events);
    if (last) {
      y = Math.max(y, Math.abs(pose.y - last.y) / c.scan);
      z = Math.max(z, Math.abs(pose.down - last.down) / c.scan);
    }
    last = pose;
  }
  const rounded = (n) => Math.round(n * 1e9) / 1e9;
  return {
    y_peak: rounded(plan.y),
    z_peak: rounded(plan.z),
    y_sampled: y,
    z_sampled: z,
    profile_over: Number(plan.over),
    over_tickets: plan.tickets.join(" "),
    plc_pass: Number(!CellSim.review(trace).failures),
    rows_sha256: hash(new Int32Array(trace.rows.flat())),
    events_sha256: hash(
      new Int32Array(trace.events.flatMap(([t, k, i, v]) => [t, CellData.events.indexOf(k), i, v])),
    ),
  };
};
function check(actual, expected) {
  for (const [k, v] of Object.entries(actual)) {
    if (k.endsWith("_sampled")) {
      // The Python CSV rounds positions to one nanometre before differencing.
      assert(Math.abs(v - Number(expected[k])) < 0.00000026, k + " " + v + " " + expected[k]);
    } else if (typeof v === "number") assert.equal(v, Number(expected[k]), k);
    else assert.equal(v, expected[k], k);
  }
}
for (const e of [info.witness, info.control]) check(measure(e.case), e);
assert.equal(CellSim.pathLimits({ ...CellData.defaults, lot: "GR", mismatch: 1 }).minimum, 254);
assert.equal(CellSim.pathLimits({ ...CellData.defaults, lot: "GRG", mismatch: 1 }).minimum, 277);
if (process.argv[2] === "--full") {
  const [header, ...records] = raw.toString().trim().split("\n");
  const fields = header.split(",");
  assert.equal(records.length, 5148);
  for (const row of records) {
    const values = row.split(",");
    assert.equal(values.length, fields.length);
    const expected = Object.fromEntries(fields.map((k, i) => [k, values[i]]));
    const c = {
      ...CellData.defaults,
      scan: +expected.scan,
      cycle: +expected.cycle,
      speed: +expected.speed,
      mismatch: +expected.alternate,
    };
    check(measure(c), expected);
  }
  console.log(records.length, "gantry profiles and WebAssembly traces checked");
}
console.log("Travel limits and the between-scan speed example agree");
