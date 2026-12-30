/* Wiring from observed behavior. The known wiring only supplies answers
 * and independent predictions. It never enters the first-scan analysis. */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import "../studio/programs.js";
import "../studio/engine.js";
import "../studio/structured.js";
import "../studio/adapter.js";
import "../studio/trial.js";
import "../studio/inference.js";

const I = CellInference;
const source = (id) => readFileSync("examples/independent/" + id + ".st", "utf8");
const known = (id) => JSON.parse(readFileSync("evidence/imported/" + id + "/signals.json"));
const job = { ...CellData.defaults, lot: "GRGR" };
const key = (m) =>
  JSON.stringify([
    CellAdapter.roles.map((r) => {
      const p = m.signals[r.key];
      return [p.name, p.type, p.invert];
    }),
    Object.entries(m.constants).sort(),
  ]);
const opposite = (p) => ({ ...p, invert: !p.invert });
const permutations = (a) =>
  a.length === 0 ? [[]] : a.flatMap((x) => permutations(a.filter((v) => v !== x)).map((b) => [x, ...b]));

// All combinations predicted independently from the documented wiring.
// Exchange entire signed contacts, rather than independently flipping bits.
function alternatives(original, bookings) {
  const s = original.signals;
  const extra = Object.entries(original.constants).map(([name, value]) => ({
    name,
    type: "BOOL",
    invert: !value,
  }));
  const gates = permutations([s.permit, s.valid, ...extra]);
  const sensors = permutations([s.beam, s.image, opposite(s.moving)]);
  const drive = permutations([s.drive_ok, opposite(s.jammed)]);
  const expected = new Set();
  for (const [permit, valid, fixed] of gates)
    for (const [beam, image, stopped] of sensors)
      for (const [drive_ok, clear] of drive)
        for (const swapped of [false, true])
          for (const name of bookings) {
            const constants = fixed ? { [fixed.name]: Number(!fixed.invert) } : {};
            const signals = {
              ...s,
              permit,
              valid,
              beam,
              image,
              moving: opposite(stopped),
              drive_ok,
              jammed: opposite(clear),
              booked: { ...s.booked, name },
            };
            if (swapped)
              Object.assign(signals, {
                good: s.scrap,
                scrap: s.good,
                receipt_reject: opposite(s.receipt_reject),
              });
            expected.add(key({ signals, constants }));
          }
  return expected;
}

async function solve(block, map, n, wanted) {
  const ticks = [];
  const { scans, maps } = await I.infer(block, 10, (i, total) => ticks.push([i, total]));
  assert.equal(ticks[0][0], 0);
  assert.deepEqual(ticks.at(-1), [scans, scans]);
  assert.equal(maps.length, n);
  assert.equal(new Set(maps.map(key)).size, n);
  let left = maps,
    answers = 0,
    split;
  while (left.length > 1) {
    const q = I.question(left);
    assert(q);
    const good = q.options.filter((c) => I.retain(c.maps, map).length);
    assert.equal(good.length, 1);
    if (q.key === "booked") {
      split = await I.distinguish(block, left, job);
      assert.deepEqual(
        split.fields.map((f) => f.name).sort(),
        I.retain(maps, map, true)
          .map((m) => m.signals.booked.name)
          .sort(),
      );
      assert.equal(split.fields.find((f) => f.name === map.signals.booked.name).value, wanted);
      assert(split.fields.some((f) => f.value === split.ticket));
    }
    left = good[0].maps;
    answers++;
    assert(answers < 12);
  }
  assert.equal(key(left[0]), key(map));
  assert(I.control(block, left[0], job).every((t) => t.passed));
  return { maps, scans, answers, split };
}

for (const [id, n, names, wrong, at] of [
  ["ParcelStation", 144, ["LastPosted", "AccountedThrough", "PreviousSample"], 1, 1240],
  ["SortLane", 144, ["nLastPosted", "cursor", "lastImage"], 1, 1240],
  ["Weiche", 432, ["Vorher", "Meldung", "Laufend"], 2, 1900],
]) {
  const block = CellST.parse(source(id)),
    map = known(id);
  const before = JSON.stringify(block);
  const { maps, scans, answers, split } = await solve(block, map, n, wrong);
  assert.equal(JSON.stringify(block), before);
  assert.equal(scans, id === "Weiche" ? 32768 : 16384);
  assert.equal(split.at, at);
  assert.equal(answers, id === "Weiche" ? 7 : 6);
  assert.deepEqual(I.prompts(maps), { [answers]: n });
  assert.equal(I.question(maps, "scrap").key, "scrap");
  assert.equal(I.question(maps, "booked").key, "good");
  assert.deepEqual(new Set(maps.map(key)), alternatives(map, names));
  const common = I.summary(maps);
  assert.equal(Object.keys(common.fixed).length, 12);
  assert(!common.fixed.good && !common.fixed.booked && !common.fixed.permit);
  assert.equal(common.uncertain.booked.length, 3);
  const invalid = structuredClone(map);
  invalid.signals.seated = opposite(invalid.signals.seated);
  assert.equal(I.retain(maps, invalid).length, 0);
  if (id === "SortLane") {
    const delayed = await I.distinguish(block, I.retain(maps, map, true), job, () => {}, "link");
    assert.equal(delayed.job.faults[0].kind, "link");
    assert.equal(delayed.fields.find((x) => x.name === "nLastPosted").value, 1);
    assert.equal(delayed.fields.find((x) => x.name === "cursor").value, 2);
    assert(delayed.at > 1230);
  }
  console.log(
    id,
    scans,
    "synthetic scans",
    n,
    "exact alternatives",
    answers,
    "choices",
    split.at,
    "ms split",
  );
}

// A different terminal layout, active-low outputs, an extra unused contact,
// and no explicit port directions. These assignments are not name hints.
const hidden = known("SortLane");
const substitutions = new Map();
for (const [i, p] of Object.values(hidden.signals).entries()) {
  const previous = p.name;
  p.name = "Z" + (992 - ((i * 191) % 733));
  substitutions.set(previous, p.name);
}
const local = source("SortLane")
  .replaceAll(/\b[A-Za-z_]\w*\b/g, (x) => substitutions.get(x) ?? x)
  .replaceAll("VAR_INPUT", "VAR")
  .replaceAll("VAR_OUTPUT", "VAR")
  .replace("PROGRAM SortLane", "PROGRAM Dock63")
  .replace("VAR\n", "VAR\n    L89 : BOOL;\n")
  .replace(
    "END_PROGRAM",
    ["servo", "divert", "phase"]
      .map((k) => {
        const p = hidden.signals[k];
        p.invert = true;
        return p.name + " := NOT " + p.name + ";";
      })
      .join("\n") + "\nEND_PROGRAM",
  );
hidden.constants.L89 = 1;
hidden.pou = "Dock63";
const opaque = CellST.parse(local);
assert.equal(Object.keys(CellAdapter.propose(opaque).signals).length, 0);
const unknown = await solve(opaque, hidden, 288, 1);
assert.equal(unknown.answers, 7);
assert.equal(unknown.maps.filter((m) => m.constants.L89 === 1).length, 144);
assert.equal(unknown.maps.filter((m) => m.constants.L89 === 0).length, 144);

// A plausible private counter must not win just because its name is familiar.
const text = source("SortLane");
const misleading = text.replaceAll("nLastPosted", "Panel9").replaceAll("cursor", "Booked");
const deceptive = CellST.parse(misleading);
const map = known("SortLane");
map.signals.booked.name = "Panel9";
const wrongMap = structuredClone(map);
wrongMap.signals.booked.name = "Booked";
const response = await I.infer(deceptive);
const plausible = I.retain(response.maps, wrongMap, true);
assert.equal(plausible.length, 3);
assert.equal(I.retain(plausible, wrongMap).length, 1);
assert.equal(I.retain(plausible, map).length, 1);
const witness = await I.distinguish(deceptive, plausible, job);
assert.equal(witness.fields.find((f) => f.name === "Booked").value, 2);
assert.equal(witness.fields.find((f) => f.name === "Panel9").value, 1);
assert(I.control(deceptive, wrongMap, job).every((r) => r.passed));
assert(CellTrial.check(misleading, wrongMap, witness.job).pass);
assert(!CellTrial.check(misleading, map, witness.job).pass);

// An actual repair need not exhibit a split. Do not manufacture evidence.
const fixed = CellST.parse(source("SortLaneFixed"));
const after = await I.infer(fixed);
const unchanged = await I.distinguish(fixed, I.retain(after.maps, known("SortLane"), true), job);
assert.deepEqual(unchanged.fields, []);

// Exclude exactly one true image from the drive predicate. A partial
// signature or a spot check could silently approve this profile.
const hole = text.replace(
  "END_PROGRAM",
  "IF qPhotocell AND NOT qInNest AND NOT qRollersMoving AND qInspectionDone AND NOT qDefect " +
    "AND qRunEnable AND qDataValid AND qDriveOK AND NOT qJammed AND NOT qBusy AND qServoReady " +
    "AND NOT qReceiptReject AND (diWorkpieceID = 2) AND (diAckID = 0) THEN oDrive := FALSE; END_IF; END_PROGRAM",
);
await assert.rejects(I.infer(CellST.parse(hole)), /No exact first-scan/);
const missing = text.replace("qPhotocell, qInNest", "qInNest").replaceAll("qPhotocell", "TRUE");
await assert.rejects(I.infer(CellST.parse(missing)), /12 to 14/);
await assert.rejects(
  I.infer(CellST.parse(text), 10, () => {
    throw Error("Stopped");
  }),
  /Stopped/,
);
const many = Array.from({ length: 42 }, (_, i) => "Display" + i);
const huge = text
  .replace("VAR_OUTPUT", "VAR_OUTPUT\n" + many.join(",") + " : DINT;")
  .replace("END_PROGRAM", many.map((v) => v + " := cursor;").join("\n") + "\nEND_PROGRAM");
await assert.rejects(I.infer(CellST.parse(huge)), /Too many indistinguishable/);

// ID 1 is outside the sparse reset probes. The independent closed loop
// must still veto a map whose controller cannot move its first piece.
const trap = CellST.parse(
  text.replace("END_PROGRAM", "IF diWorkpieceID = 1 THEN oDrive := FALSE; END_IF; END_PROGRAM"),
);
const model = await I.infer(trap);
assert.equal(I.retain(model.maps, known("SortLane")).length, 1);
assert(I.control(trap, known("SortLane"), job).every((r) => !r.passed));
console.log(
  "Opaque local ports, misleading labels, abstention, single-image hole and stalled-first-part controls passed",
);
