/* The import path must execute source. No filename, declaration order,
 * port spelling, precompiled block ID or known patch may be required. */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import "../studio/programs.js";
import "../studio/engine.js";
import "../studio/structured.js";
import "../studio/adapter.js";
import "../studio/trial.js";
import "../studio/return.js";
import "../studio/causes.js";
import "../studio/wiring.js";

const read = (p) => readFileSync(p, "utf8");
const parsed = (p) => JSON.parse(read(p));
const src = read("examples/independent/ParcelStation.st");
const block = CellST.parse(src);
const map = CellAdapter.propose(block);
assert.equal(Object.keys(map.signals).length, 23);
for (const d of CellData.incidents) {
  for (let k = 0; k < 2; k++) {
    const text = read(k ? d.folder + "/proposed.st" : d.source);
    const plc = CellAdapter.setup(text);
    const ref = CellSim.replay(d.variants[k], d.case);
    assert.deepEqual(plc.run(d.case).trace, ref, d.project);
    assert.deepEqual(
      plc.tape(d.case, ref.rows),
      ref.rows.map((r) => r.slice(24)),
    );
    assert.deepEqual(WebAssembly.Module.imports(plc.executable(d.case.scan)), [
      { module: "cell", name: "memory", kind: "memory" },
    ]);
  }
}
console.log("16 imported source units reproduced all archived scans and events");

const red = parsed("evidence/imported/ParcelStation/record.json");
const yellow = parsed("evidence/imported/SortLane/record.json");
const timed = parsed("evidence/imported/Weiche/record.json");
for (const [name, record, ids, width, aligned] of [
  ["ParcelStation", red, [2, 1], 1, 12],
  ["SortLane", yellow, [2, 1], 36, 8],
  ["Weiche", timed, [3, 2], 11, 0],
]) {
  const loc = "evidence/imported/" + name + "/";
  assert.equal(read("examples/independent/" + name + ".st"), record.source);
  const replay = await CellTrial.reproduce(record);
  assert.equal(replay.job.faults[0].span, width);
  const through = Math.max(...ids);
  assert.equal(replay.initial.lot.slice(0, through), replay.job.lot.slice(0, through));
  assert.deepEqual([replay.signature.ticket, replay.signature.credited], ids);
  const { plc, control, incident } = CellTrial.validate(replay);
  assert(control.pass && !incident.pass);
  assert(incident.ledger.totals_match);
  if (name !== "ParcelStation") {
    assert.equal(incident.ledger.mismatches.length, 1);
    assert.deepEqual(incident.trace.rows.at(-1).slice(29, 32), control.trace.rows.at(-1).slice(29, 32));
  }
  const why = CellCauses.explain(replay);
  assert.deepEqual(JSON.parse(JSON.stringify(why)), parsed(loc + "decisions.json"));
  assert(why.experiments.some((g) => g.isolates));
  assert(why.experiments.some((g) => !g.isolates));
  const prior = why.chain.find((n) => n.role === "receipt" && n.value === ids[1]);
  assert(prior && prior.sample < why.release);
  const states = CellCauses.transfer(replay);
  assert.deepEqual(states, parsed(loc + "state.json"));
  const witnesses = states.tests.filter((t) => t.bidirectional);
  assert.equal(witnesses.length, 1);
  assert.equal(witnesses[0].changes.length, name === "Weiche" ? 2 : 1);
  for (const field of witnesses[0].changes) {
    assert(!Object.values(record.mapping.signals).some((v) => v.name.toUpperCase() === field.field));
  }
  if (name === "Weiche") {
    assert.equal(states.pairs, 3);
    assert.equal(states.tests.filter((t) => t.changes.length === 1 && t.restore.all_ids).length, 2);
  }
  const proposed = CellCauses.suggest(replay, why);
  assert.equal(proposed.candidate, read(loc + "proposed.st"));
  assert.equal(proposed.patch, read(loc + "controller.patch"));
  assert.equal(CellAdapter.adapter(plc.block, plc.map), read(loc + "adapter.c"));
  const r = proposed.verdict;
  assert(r.accepted && r.motion && r.passed === r.total);
  assert.equal(r.orders.passed, 504);
  assert.equal(new Set(r.orders.tests.map((t) => t.job.lot)).size, 126);
  assert.equal(r.transport.clock, 0);
  assert.equal(r.transport.aligned, aligned);
  if (width > 1) assert.equal(r.transport.expired, 12);
  assert.equal(r.changed[0], record.signature.at);
  assert.equal(r.trigger[2], ids[0]);
  assert.deepEqual(CellTrial.read(CellTrial.portable(record)), record);
  assert(!CellTrial.portable(record).includes(record.source));
  console.log(name, "unchanged source, receipt, decisions, transfer and proposed edit passed");
}
assert.equal(timed.mapping.constants.Wartung, 0);
assert.equal(Object.keys(CellAdapter.propose(CellST.parse(timed.source)).signals).length, 0);
assert.equal(CellST.parse(timed.source).ports.find((p) => p.raw === "Meldung").scope, "VAR");
assert.equal(yellow.search.shorter, 385);
assert.equal(yellow.signature.lag.delay_ms, 40);
assert.deepEqual(red.job.faults, [{ at: 1230, span: 1, kind: "pause" }]);

for (const change of [
  (d) => d.original.rows[0][0]++,
  (d) => d.original.events[4][2]++,
  (d) => d.control.rows.pop(),
  (d) => (d.mapping.signals.booked.type = "UINT"),
  (d) => (d.job.extra = "unknown"),
  (d) => d.search.neighbors++,
  (d) => d.signature.ticket--,
  (d) => (d.request.kind = "link"),
]) {
  const bad = structuredClone(red);
  change(bad);
  assert.throws(() => CellTrial.validate(bad));
}
const over = structuredClone(red);
over.search.attempts++;
await assert.rejects(CellTrial.reproduce(over), /changed/);
assert.throws(() => CellTrial.read(CellTrial.portable(red) + CellTrial.portable(red)), /unique/);
for (const edit of [
  (m) => (m.signals.receipt = m.signals.part),
  (m) => (m.signals.booked = m.signals.receipt),
  (m) => (m.signals.receipt.invert = true),
  (m) => (m.signals.permit.name = "doesNotExist"),
  (m) => delete m.signals.valid,
  (m) => delete m.signals.booked,
  (m) => (m.signals.unknown = {}),
  (m) => (m.constants.Wrong = 1),
  (m) => (m.hiddenCommand = "unsupported"),
]) {
  const bad = structuredClone(map);
  edit(bad);
  assert.throws(() => CellAdapter.bind(block, bad));
}
const partly = structuredClone(map);
delete partly.signals.good;
delete partly.signals.scrap;
const suggestion = await CellWiring.probe(block, partly);
assert.equal(suggestion.passed, 1);
assert.equal(suggestion.common.length, 2);
assert.equal(partly.signals.good, undefined);
const unknown = structuredClone(map);
delete unknown.signals.permit;
delete unknown.signals.valid;
const uncertain = await CellWiring.probe(block, unknown);
assert(uncertain.passed > 1 && uncertain.common.length === 0);
assert.equal(CellWiring.choices(block, CellAdapter.empty(block)), null);
const stopped = src.replace("END_FUNCTION_BLOCK", "BeltRun := FALSE;\nEND_FUNCTION_BLOCK");
await assert.rejects(CellTrial.search(CellAdapter.setup(stopped)), /undisturbed job/);
await assert.rejects(
  CellTrial.search(CellAdapter.setup(read("examples/independent/Corrected.st")), { job: { lot: "RG" } }),
  /Other timings remain untested/,
);
for (const invalid of [
  src + " PROGRAM Two END_PROGRAM",
  src.replace("ReleaseNo, CarrierNo : INT", "ReleaseNo AT %IW1 : INT"),
  src.replace("RunEnable,", "RunEnable, runenable,"),
  src.replace("GripRequest := FALSE", "PhotoCell := FALSE"),
  src.replace("PreviousSample;", "UndefinedWord;"),
  src.replace("Status := 0", "Status := TRUE"),
  src.replace("Status := 0", "Status := Unexpected(Status)"),
  "FUNCTION_BLOCK Bad VAR a : REAL; END_VAR END_FUNCTION_BLOCK",
  "(* nested (* x *)",
]) {
  assert.throws(() => CellST.parse(invalid));
}
const loop = CellAdapter.setup(src.replace("Status := 0;", "WHILE TRUE DO Status := 0; END_WHILE;"));
assert.throws(() => loop.run(CellData.defaults), /loop budget/);
assert.deepEqual(
  CellSim.replay(0, CellData.incidents[0].case),
  parsed(CellData.incidents[0].folder + "/original.json"),
);
console.log("Map ambiguity, tampering, abstention and bounded execution passed");

// Arbitrary I/O names, shuffled declarations, active low permit, no
// alias-derived fields, one unused constant, UTF-8, BOM and CRLF bytes.
const alias = structuredClone(map);
let unfamiliar = src.replaceAll("ParcelStation", "Station_71");
let serial = 1;
for (const link of Object.values(alias.signals)) {
  const token = "F_" + (101 + 37 * serial++).toString(16);
  unfamiliar = unfamiliar.replaceAll(new RegExp("\\b" + link.name + "\\b", "gi"), token);
  link.name = token;
}
alias.pou = "Station_71";
alias.signals.permit.invert = true;
const permit = alias.signals.permit.name;
unfamiliar = unfamiliar
  .replace("IF " + permit + " AND", "IF NOT " + permit + " AND")
  .replace("VAR_INPUT", "VAR_INPUT\n    Aux_Mode : BOOL;")
  .replace(
    /(VAR_(?:INPUT|OUTPUT)\n)([^]*?)END_VAR/g,
    (_, a, b) => a + b.trim().split("\n").reverse().join("\n") + "\nEND_VAR",
  );
alias.constants.Aux_Mode = 1;
unfamiliar = "\uFEFF(* Zähler · </script><script>test</script> *)\r\n" + unfamiliar.replaceAll("\n", "\r\n");
const foreign = CellAdapter.setup(unfamiliar, alias);
assert.equal(Object.keys(CellAdapter.propose(foreign.block).signals).length, 0);
const proof = await CellTrial.search(foreign, {
  kind: "pause",
  job: { lot: "RGR", scan: 13, bus: 9, mismatch: 1 },
});
assert.equal(proof.source, unfamiliar);
assert.equal(proof.job.lot, "RG");
assert.equal(proof.signature.credited, 1);
const correction = CellCauses.suggest(proof);
assert(correction.verdict.accepted);
assert(correction.candidate.includes(alias.signals.booked.name + " := " + alias.signals.receipt.name));
assert(correction.candidate.startsWith("\uFEFF"));
assert(!CellTrial.portable(proof).includes("<script>test"));
assert.equal(CellTrial.read(CellTrial.portable(proof)).source, unfamiliar);
assert.equal(
  await CellTrial.input({ size: 16, arrayBuffer: async () => new TextEncoder().encode("\uFEFFö").buffer }),
  "\uFEFFö",
);
console.log("Opaque names, shuffled I/O, inverted input, unused input, CRLF and UTF-8 round-tripped");
