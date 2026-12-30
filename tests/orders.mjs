/* Discovery and acceptance must still work after all embedded examples are removed. */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import "../studio/programs.js";
import "../studio/engine.js";
import "../studio/structured.js";
import "../studio/adapter.js";
import "../studio/inference.js";
import "../studio/trial.js";
import "../studio/return.js";
import "../studio/orders.js";

const read = (p) => readFileSync(p, "utf8");
const data = (p) => JSON.parse(read(p));
const base = "examples/independent/startup/";
const folder = base + "FirstCycle/";
const src = read(folder + "FirstCycle.st");
const known = data(folder + "map.json");
const settings = { ...CellData.defaults, ...data(base + "order.json"), lot: "GRGR" };
const plc = CellAdapter.setup(src, known);
assert.equal(CellData.importExamples[3].source, src);
assert.equal(CellData.importExamples[3].parameters.lot, "GRGR");
CellData.importExamples.length = 0;
assert.deepEqual(CellAdapter.propose(plc.block).signals, {});
await assert.rejects(CellInference.infer(plc.block), /No exact first-scan/);
for (const n of [-1, 1.5, 9])
  await assert.rejects(CellInference.infer(plc.block, 10, undefined, n), /zero to eight/);
const warmed = await CellInference.infer(plc.block, settings.scan, undefined, 1);
assert.equal(warmed.scans, 65536);
assert.deepEqual(CellInference.prompts(warmed.maps), { 8: 1152 });
const pins = CellInference.commandPins(plc.block, warmed.maps);
assert.deepEqual(CellInference.prompts(pins), { 6: 288 });
assert.equal(CellInference.retain(pins, known).length, 1);
assert.equal(warmed.maps.length, 1152);
assert.equal(CellInference.summary(warmed.maps).fixed.booked.name, "W924");
assert.deepEqual(
  CellInference.summary(warmed.maps)
    .uncertain.pick.map((p) => p.name)
    .sort(),
  ["CanLift", "W884"],
);
assert(CellInference.control(plc.block, known, settings).every((r) => r.passed));
await assert.rejects(CellTrial.search(plc, { job: settings }), /No wrong-ticket/);
assert.equal(plc.block.source, src);
console.log("Startup abstention, 1,152 possibilities and both mirrored commands verified");

const narrow = read("tests/fixtures/narrow-fix.st");
for (const [kind, mode, expected, pulse, failed] of [
  ["pause", "either", 243, 19, 56],
  ["link", "link", 123, 38, 88],
]) {
  const { log, doc } = await CellOrders.search(plc, { job: settings, kind: mode });
  const evidence = "evidence/orders/" + kind + "/";
  assert.equal(log.orders.length, 31);
  assert.equal(log.healthy, 31);
  assert.equal(log.disturbances, expected);
  assert.deepEqual(log, data(evidence + "order-search.json"));
  assert.deepEqual(doc, data(evidence + "record.json"));
  assert.equal(doc.job.lot, "GGGRG");
  assert.equal(doc.job.faults[0].span, pulse);
  assert.equal(doc.signature.ticket, 5);
  assert.equal(doc.signature.credited, 4);
  assert.equal(doc.original.rows.length, 884);
  const profile = CellTrial.gradeContext(doc);
  assert.deepEqual(profile, data(evidence + "grade-context.json"));
  assert.deepEqual(profile.supports, ["***R*"]);
  assert.equal(profile.matches, 16);
  assert.equal(profile.passing, 16);
  assert(profile.exact);
  assert.equal(profile.nearest, "GGGGG");
  const wrong = CellTrial.verify(doc, narrow);
  assert.equal(wrong.passed, 162);
  assert.equal(wrong.orders.passed, 504);
  assert.equal(wrong.grades.passed, failed);
  assert.equal(wrong.grades.first.job.lot, "GGGRR");
  assert.equal(wrong.grades.total - wrong.grades.passed, 8);
  assert(wrong.motion && !wrong.accepted);
  const proposed = CellTrial.verify(doc, read(evidence + "proposed.st"));
  assert(proposed.accepted && proposed.motion);
  assert.deepEqual(proposed.grades, data(evidence + "verification.json"));
  assert.deepEqual(proposed.windows, data(evidence + "windows.json"));
  assert.deepEqual(proposed.window_replays, { pause: 261, link: 20 });
  assert.equal(proposed.windows.pause.original_wrong, 1737);
  assert.equal(proposed.windows.link.original_wrong, 948);
  const file = "output/orders/FirstCycle-" + kind;
  assert.equal(CellTrial.runner(doc), read(file + ".mjs"));
  assert.equal(CellTrial.portable(doc), read(file + ".html"));
  const accepted = JSON.parse(
    execFileSync(process.execPath, [file + ".mjs", folder + "engineer.st"], { encoding: "utf8" }),
  );
  assert.deepEqual(accepted, data("results/orders/" + kind + "-node.json").engineer);
  assert(accepted.accepted);
  console.log(
    kind,
    expected,
    "exposures. Incomplete repair rejected despite passing 162 timing and 504 order checks.",
  );
}
const stopped = CellAdapter.setup(
  src.replace("Ahead := ActiveRack", "Ahead := FALSE AND ActiveRack"),
  known,
);
const blocked = await CellOrders.search(stopped, { job: settings });
assert.equal(blocked.doc, null);
assert.equal(blocked.log.orders.length, 124);
assert.equal(blocked.log.healthy, 0);
assert.equal(blocked.log.disturbances, 0);
assert.match(CellOrders.describe(blocked.log), /124 failed controls/);
await assert.rejects(
  CellOrders.search(plc, { job: settings }, () => {
    throw Error("User stopped");
  }),
  /User stopped/,
);
await assert.rejects(CellOrders.search(plc, { kind: "frame" }), /supported/);
console.log("No diagnosis from suppressed operation, cancellation or invalid exposure");
