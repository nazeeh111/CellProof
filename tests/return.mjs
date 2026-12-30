/* Recovery regressions with every in-memory example removed. */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { spawnSync } from "node:child_process";
import "../studio/programs.js";
import "../studio/engine.js";
import "../studio/structured.js";
import "../studio/adapter.js";
import "../studio/trial.js";
import "../studio/return.js";
import "../studio/orders.js";

const read = (p) => readFileSync(p, "utf8");
const archive = "results/return-window/";
const data = (p) => JSON.parse(p.endsWith(".gz") ? gunzipSync(readFileSync(p)) : read(p));
const load = (p) => data(archive + p);
const stored = (k) => data("evidence/orders/" + k + "/record.json");
const file = (role) =>
  "tests/fixtures/" +
  { shifted: "shifted-fix", isolated: "isolated-fault", combined: "grade-delay" }[role] +
  ".st";
CellData.importExamples.length = 0;
const doc = stored("pause");
const code = read(file("isolated"));
const plc = CellAdapter.setup(code, doc.mapping);
const job = { ...doc.job, lot: "GRGR", faults: [] };
assert.deepEqual(CellAdapter.propose(plc.block).signals, {});
const quick = await CellOrders.search(plc, { job });
assert.equal(quick.doc, null);
assert.deepEqual(quick.log, load("sparse.json.gz"));
assert.equal(quick.log.disturbances, 992);
await assert.rejects(CellTrial.search(plc, { job: doc.job, kind: "pause" }), /100 targeted trials/);
const deep = await CellWindow.find(plc, { job, orders: true });
assert.deepEqual(deep.log, load("search.json"));
assert.deepEqual(deep.doc, load("search-case.json.gz"));
assert.deepEqual(await CellTrial.reproduce(deep.doc), deep.doc);
assert.deepEqual(deep.doc.job.faults, [{ kind: "pause", at: 3816, span: 37 }]);
assert.equal(deep.doc.search.shorter, 702);
assert.equal(deep.doc.signature.at, 3861);
console.log(
  "Unlabelled program found from a different initial order",
  deep.log.placements,
  "placements in",
  deep.log.simulations,
  "simulations",
);
const tampered = load("search-case.json.gz");
tampered.request.seed.span++;
await assert.rejects(CellTrial.reproduce(tampered), /selected timing/);
await assert.rejects(
  CellWindow.find(plc, { job, orders: true }, () => {
    throw Error("cancel");
  }),
  /cancel/,
);
assert.throws(() => CellWindow.fault(doc, 3807, 11), /Outside/);
assert.throws(() => CellWindow.fault(doc, 3825, 111), /Outside/);
assert.throws(() => CellWindow.fault(doc, 3825.5, 1), /Outside/);
assert.throws(() => CellWindow.fault(doc, 3826, 1), /Outside/);
assert.deepEqual(CellWindow.fault(doc, 3825, 110), { kind: "pause", at: 3825, span: 110 });
for (const [kind, width, shorter] of [
  ["pause", 55, 1539],
  ["link", 77, 912],
]) {
  const original = stored(kind);
  const f = CellWindow.fault(original, original.job.faults[0].at, width);
  const next = await CellWindow.reduce(original, read(file("shifted")), f);
  assert.deepEqual(next, load(kind + "-follow-up.json.gz"));
  assert.equal(next.search.shorter, shorter);
  assert.deepEqual(await CellTrial.reproduce(CellTrial.read(CellTrial.portable(next))), next);
  assert.equal(next.signature.credited, 4);
  assert.equal(next.signature.ticket, 5);
  assert.deepEqual(next.original.rows.at(-1).slice(29, 32), [4, 1, 5]);
  console.log(kind, "follow-up certified", width, "ms", shorter, "shorter intervals");
}
// Equal scan words can still have a different throughput verdict when the
// absolute return time is on the availability-credit boundary.
const base = "evidence/imported/ParcelStation/";
const fixed = CellAdapter.setup(read(base + "proposed.st"), data(base + "signals.json"));
const tight = { ...CellData.defaults, lot: "GG", speed: 550, dwell: 150, cycle: 655, faults: [] };
const clean = CellTrial.evaluate(fixed, tight);
assert(clean.pass);
const mask = { kind: "pause", at: 2360, span: 9 };
const template = {
  job: { ...tight, faults: [mask] },
  signature: { ticket: 2, kind: "pause" },
  control: clean.trace,
};
const before = CellTrial.evaluate(fixed, template.job);
const after = CellTrial.evaluate(fixed, { ...tight, faults: [{ ...mask, span: 10 }] });
assert.deepEqual(before.trace.rows, after.trace.rows);
assert.equal(before.audit.failures, "A05");
assert.equal(before.audit.home, 2560);
assert.equal(after.audit.home, after.audit.limit);
assert(after.pass);
const panel = CellWindow.compare(fixed, fixed, template, clean).report;
const bands = panel.rows.find((r) => r.at === mask.at).runs;
const classify = (w) => bands.find(([lo, hi]) => lo <= w && w <= hi)[3];
assert.equal(classify(9), "A05");
assert.equal(classify(10), "pass");
console.log("Identical scans at 9 and 10 ms correctly placed on opposite sides of the deadline");
if (process.argv.includes("--exports")) {
  for (const kind of ["pause", "link"])
    for (const role of ["shifted", "isolated", "combined"]) {
      const run = spawnSync(
        process.execPath,
        ["output/orders/FirstCycle-" + kind + ".mjs", file(role)],
        { encoding: "utf8" },
      );
      assert.equal(run.status, 1, run.stderr);
      const answer = JSON.parse(run.stdout);
      assert.deepEqual(answer, load(kind + "-" + role + "-node.json"));
      assert.equal(answer.other_orders?.checked, role === "combined" ? 9513 : undefined);
      assert.equal(answer.first_failure.job.lot, role === "combined" ? "GGGRR" : "GGGRG");
      console.log(kind, role, "rejected by the standalone regression");
    }
}
