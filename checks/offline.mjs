// Optional, non-browser DOM smoke test for the single-file distribution.

const { parseHTML } = await import(process.env.DOM_MODULE || "linkedom/worker");
import { createRequire } from "node:module";
import fs from "node:fs";
const require = createRequire(import.meta.url);
const { createCanvas, GlobalFonts } = require("@napi-rs/canvas");
GlobalFonts.registerFromPath("studio/fonts/PlexSans-Regular.woff2", "IBM Plex Sans");
const html = fs.readFileSync("output/CellProof.html", "utf8");
const { window, document } = parseHTML(html);
globalThis.window = window;
globalThis.document = document;
window.devicePixelRatio = 1.5;
globalThis.ResizeObserver = class {
  observe() {}
};
document.fonts = { ready: Promise.resolve() };
const $ = (id) => document.getElementById(id);
for (const [id, w, h] of [
  ["cell", 640, 300],
  ["waves", 1040, 145],
]) {
  let canvas = createCanvas(w * 2, h * 2);
  let dom = $(id);
  Object.defineProperties(dom, {
    clientWidth: { get: () => w },
    clientHeight: { get: () => h },
    width: { get: () => canvas.width, set: (n) => (canvas.width = n) },
    height: { get: () => canvas.height, set: (n) => (canvas.height = n) },
  });
  dom.getContext = () => canvas.getContext("2d");
  dom.render = () => canvas.toBuffer("image/png");
}
for (const d of document.querySelectorAll("dialog")) {
  d.showModal = () => d.setAttribute("open", "");
  d.close = () => d.removeAttribute("open");
}
const select = Object.getPrototypeOf($("incidentMobile"));
Object.defineProperty(select, "value", {
  get() {
    return this._v ?? this.querySelector("option")?.getAttribute("value");
  },
  set(v) {
    this._v = String(v);
  },
});
Object.defineProperty($("params"), "elements", {
  get() {
    return Object.fromEntries(
      [...this.querySelectorAll("[name]")].map((e) => [e.getAttribute("name"), e]),
    );
  },
});
const vm = require("node:vm");
const crypto = require("node:crypto");
const assert = require("node:assert/strict");
const files = [...html.matchAll(/<script>([^]*?)<\/script>/g)];
assert.equal(files.length, 20);
for (const [, s] of files) {
  const hash = crypto.createHash("sha256").update(s).digest("base64");
  assert(html.includes("'sha256-" + hash + "'"));
  vm.runInThisContext(s);
}
await document.fonts.ready;
assert.equal($("ledger").textContent, "Good121Reject000Total121");
assert.equal(document.querySelectorAll(".windows button").length, 14);
assert.equal(Object.keys(OfflineFiles).length, 30);
for (const [k, value] of Object.entries(OfflineFiles))
  assert.deepEqual(Buffer.from(value, "base64"), fs.readFileSync("studio/" + k));
document.querySelector('[data-tab="causes"]').click();
$("openReset").click();
assert($("finding").textContent.includes("fell from 1 to 0"));
assert.equal($("timeNow").textContent, "1,230 ms");
assert($("telemetry").textContent.endsWith("2 / 0"));
assert($("log").textContent.includes("Booked ID reset"));
$("after").click();
assert($("telemetry").textContent.endsWith("2 / 1"));
$("next").click();
assert($("telemetry").textContent.endsWith("2 / 2"));
document.querySelector('[data-tab="causes"]').click();
$("zeroDelay").click();
assert($("finding").textContent.includes("credits a piece twice"));
assert.equal($("timeNow").textContent, "1,240 ms");
document.querySelector('[data-tab="causes"]').click();
$("pauseCarry").click();
assert($("finding").textContent.includes("credits a piece twice"));
assert($("settings").textContent.includes("GRGRGR"));
assert($("pauseHere").disabled);
document.querySelector('[data-tab="causes"]').click();
$("pauseReceipt").click();
assert($("finding").textContent.includes("fell from 1 to 0"));
assert.equal($("timeNow").textContent, "1,410 ms");
$("reset").click();
document.querySelector('[data-tab="causes"]').click();
document.querySelector(".windows button").click();
assert($("finding").textContent.includes("credits a piece twice"));
$("reset").click();
console.log($("title").textContent, $("finding").textContent, $("ledger").textContent);
assert($("waves").render().length > 1000);
for (const b of document.querySelectorAll("#incidentList button")) {
  b.click();
  if (b.textContent.includes("Missed receipt")) {
    assert.equal($("timeNow").textContent, "590 ms");
    assert($("finding").textContent.includes("uncredited"));
    document.querySelector('[data-tab="causes"]').click();
    $("pauseCarry").click();
    assert($("finding").textContent.includes("no failure"));
    document.querySelector('[data-tab="causes"]').click();
    $("pauseReceipt").click();
    assert.equal($("timeNow").textContent, "750 ms");
    assert($("finding").textContent.includes("uncredited"));
    $("reset").click();
  }
  assert.equal(document.querySelectorAll("#causes a[download]").length, 2);
  console.log(b.textContent, $("timeNow").textContent, $("finding").textContent);
  $("after").click();
  document.querySelector('[data-tab="causes"]').click();
  $("mini").click();
  if ($("reset").hidden) throw Error("No custom indicator");
  $("reset").click();
  document.querySelector('[data-tab="checks"]').click();
  if (!$("checks").textContent.includes("Original scans")) throw Error("No qualification");
  assert.equal(document.querySelectorAll("#checks a[download]").length, 2);
  $("search").click();
  if (!$("finding").textContent.includes("Found in")) throw Error("No failure found");
}
document.querySelector("#incidentList button").click();
$("configure").click();
$("params").elements.scan.value = "8";
$("mismatch").checked = true;
$("params").onsubmit({ preventDefault() {} });
if (!$("settings").textContent.includes("Scan 8"))
  throw Error("Bad parameters " + $("formError").textContent);
console.log("Edited run", $("settings").textContent, $("finding").textContent);
$("pauseHere").click();
console.log("Disturbances", $("faults").children.length);
$("params").onsubmit({ preventDefault() {} });
$("prev").click();
$("next").click();
$("turn").click();
$("viewAll").click();
assert($("eventList").children.length > 6);
$("events").close();
document.querySelector("#incidentList button").click();
const lab = () => document.querySelector('[data-tab="timingLab"]').click();
const gridReady = async () => {
  for (let i = 0; i < 100; i++) {
    if ($("gridStatus").textContent === "117 lines tested") return;
    await new Promise((resolve) => setTimeout(resolve, 10));
  }
  throw Error("Grid did not complete");
};
lab();
await gridReady();
assert.equal(document.querySelectorAll("[data-grid-speed]").length, 117);
assert($("cueBars").textContent.includes("1,130 ms"));
assert($("lineResult").textContent.includes("Fixed time misses"));
assert.equal($("studyCase").querySelectorAll("option").length, 72);
assert.equal(document.querySelectorAll("button.point.over").length, 18);
assert($("cueLegend").textContent.includes("Above slide limit"));
document.querySelector('[data-grid-speed="1100"][data-grid-cycle="240"]').click();
assert($("pathStatus").textContent.includes("exceeds"));
assert.equal($("matchSpeed").hidden, false);
assert($("matchSpeed").textContent.includes("277 ms"));
$("matchSpeed").click();
assert.equal($("matchSpeed").hidden, true);
assert($("pathStatus").textContent.includes("within"));
assert($("lineSettings").textContent.includes("277 ms"));
assert(!$("cueBars").textContent.includes("1,130 ms"));
$("studyCase").value = "-1";
$("studyCase").onchange();
await gridReady();
assert($("cueBars").textContent.includes("1,130 ms"));
$("cueScan").value = "0";
$("updateLab").click();
assert(!$("labError").hidden);
$("cueScan").value = "9";
$("cueStartup").value = "140";
$("updateLab").click();
await gridReady();
assert($("labError").hidden);
document.querySelector('[data-grid-speed="1200"][data-grid-cycle="450"]').click();
assert($("lineSettings").textContent.includes("1200 mm/s"));
$("studyCase").value = "0";
$("studyCase").onchange();
await gridReady();
assert.equal($("studyStatus").textContent, "Retuned study line");
$("studyCase").value = "-1";
$("studyCase").onchange();
document.querySelector('[data-run-rule="milestone"]').click();
assert.equal($("timeNow").textContent, "1,200 ms");
const saved = JSON.parse(fs.readFileSync("examples/cellproof-restart-timing.json", "utf8"));
const openTiming = async (v) =>
  $("file").onchange({
    target: { value: "file", files: [{ size: 2000, text: async () => JSON.stringify(v) }] },
  });
await openTiming(saved);
await gridReady();
assert.equal($("timingLab").hidden, false);
assert.equal($("error").hidden, true);
saved.runs.milestone.onset++;
await openTiming(saved);
assert.equal($("error").hidden, false);
const buttons = Array.from(document.querySelectorAll("#incidentList button"));
buttons[1].click();
lab();
await gridReady();
const loss = CellData.comparisons.cases.beam.findIndex(
  (d) => d[0] === 1215 && d[2] === 120 && d[3] === 15,
);
assert(loss >= 0);
$("studyCase").value = String(loss);
$("studyCase").onchange();
await gridReady();
assert($("lineResult").textContent.includes("Only fixed time"));
console.log("Timing lab passed including 117 settings, imported records and a known landmark loss");
document.querySelector('[data-tab="causes"]').click();
$("openGlint").click();
assert.equal($("timeNow").textContent, "300 ms");
assert($("causes").textContent.includes("268 ms image"));
assert($("checks").textContent.includes("268 / 268"));
document.querySelector('[data-tab="causes"]').click();
document.querySelector('[data-eye="114"]').click();
assert($("eyeNote").textContent.includes("no scan"));
$("openPulse").click();
assert($("finding").textContent.includes("no failure"));
document.querySelector('[data-tab="causes"]').click();
document.querySelector('[data-eye="120"]').click();
$("openPulse").click();
assert($("finding").textContent.includes("139 ms"));
console.log("Optical pulse map reproduced the missed input and both grip failures");
buttons[0].click();
document.querySelector('[data-tab="cameraLab"]').click();
assert.equal($("cameraLab").hidden, false);
assert.equal($("camImages").textContent, "2 eligible scans · 1 distinct image");
assert($("camFrames").textContent.includes("280 ms, 285 ms"));
assert($("camAudit").textContent.includes("match the actual trays"));
assert($("camDifference").textContent.includes("391 PLC input and output records"));
document.querySelector('[data-camera="timed"]').click();
assert($("camDifference").textContent.includes("300 ms"));
assert($("camFrames").textContent.includes("Reject · correct"));
$("camLine").value = "-2";
$("camLine").onchange();
assert($("camAudit").textContent.includes("329 ms"));
assert($("camFrames").textContent.includes("Sample 287 ms"));
$("camCase").value = "persistent";
$("camCase").onchange();
assert($("camPatch").disabled);
assert($("camExtract").textContent.includes("No correction"));
$("camCase").value = "clean";
$("camCase").onchange();
$("camLine").value = "87";
$("camLine").onchange();
document.querySelector('[data-camera="uniform"]').click();
assert($("camCommand").textContent.includes("--witness uniform"));
assert($("camRows").textContent.includes("Late"));
const cameraDoc = JSON.parse(fs.readFileSync("examples/cellproof-camera.json", "utf8"));
await openTiming(cameraDoc);
assert.equal($("cameraLab").hidden, false);
assert.equal($("error").hidden, true);
cameraDoc.runs.two.wrong = 0;
await openTiming(cameraDoc);
assert.equal($("error").hidden, false);
console.log("Single-file camera lab passed including the inclusive age limit and a late control");

document.querySelector('[data-tab="restartLab"]').click();
assert.match($("cutHeadline").textContent, /A04 at 660 ms/);
assert.equal(document.querySelectorAll("#cutProof button").length, 12);
assert.equal(document.querySelectorAll("#cutScores .cpStrip").length, 8);
$("alwaysCut").checked = true;
$("alwaysCut").onchange();
assert.match($("cutFacts").textContent, /Receipt #1/);
document.querySelector("#cutProof button").click();
assert.match($("cutLabel").textContent, /3,900 ms/);
const reset = JSON.parse(fs.readFileSync("examples/restart-blackout.json", "utf8"));
await openTiming(reset);
assert.match($("cutHeadline").textContent, /A04 at 660 ms/);
assert.deepEqual(CellRestart.record(reset.case, reset.restart), reset);
reset.modes.late.markers[0][1]++;
await openTiming(reset);
assert.equal($("error").hidden, false);
console.log("Reset strips, identical inputs and an altered history checked");
$("importSource").click();
assert(!$("importLab").hidden);
const asFile = (name, bytes) => ({
  name,
  size: bytes.length,
  arrayBuffer: async () => Uint8Array.from(bytes).buffer,
  text: async () => bytes.toString("utf8"),
});
const upload = async (id, name, raw) =>
  $(id).onchange({ target: { files: [asFile(name, raw)], value: name } });
const sample = (name) => fs.readFileSync("examples/independent/" + name + ".st");
const input = sample("ParcelStation");
await upload("sourceFile", "carton.st", input);
assert.equal($("declaredSource").textContent, input.toString());
assert.match($("mapTitle").textContent, /23 of 23/);
assert(!$("findCredit").disabled);
assert.match($("generatedCode").textContent, /RELEASENO.value = x\[13\]/);
$("bind-booked").value = "";
$("bind-booked").onchange();
assert($("findCredit").disabled);
await $("probeMap").onclick();
assert.match($("mapAdvice").textContent, /1 \/ 1/);
$("mapAdvice").querySelector("button").click();
assert(!$("findCredit").disabled);
const packet = await $("findCredit").onclick();
assert(packet, $("intakeStatus").textContent);
assert.match($("creditHeadline").textContent, /Ticket #2 landed.*#1/);
assert.match($("creditPath").textContent, /PreviousSample/);
assert.match($("proposalDiff").textContent, /LastPosted := ReleaseNo/);
assert.match($("laneTotals").textContent, /12 \/ 12/);
assert.equal($("atCredit").textContent, "1,240 ms");
$("backCredit").click();
assert.equal($("atCredit").textContent, "1,230 ms");
$("toCredit").click();
$("pasteEdit").click();
assert.equal($("candidateST").value, input.toString());
await $("runEdit").onclick();
assert.match($("editStatus").textContent, /Rejected/);
await upload("editedFile", "Repaired.st", sample("Corrected"));
assert.match($("editStatus").textContent, /Passed.*150 \/ 150/);
assert.match($("compareCredit").textContent, /Edit/);
await upload("mapFile", "wiring.json", Buffer.from(JSON.stringify(packet.mapping)));
assert($("ticketResults").hidden);
await upload("file", "ticket.html", Buffer.from(CellTrial.portable(packet)));
assert.match($("creditHeadline").textContent, /Ticket #2 landed/);
assert.equal($("file").value, "");
// Infer the opaque timer wiring from a bare file. The terminal list is
// supplied by the human in this test, never passed into the probe.
await upload("sourceFile", "foreign.st", sample("Weiche"));
assert($("findCredit").disabled);
assert.match($("mapTitle").textContent, /0 of 23/);
const panel = $("inferenceReview");
const choose = async (label) => {
  const button = Array.from(panel.querySelectorAll("button")).find((b) => b.textContent === label);
  assert(button, label + " · " + panel.textContent.slice(-900));
  await button.onclick();
};
const aborted = $("inferMap").onclick();
$("stopCredit").click();
await aborted;
assert.equal(panel.textContent, "");
assert($("findCredit").disabled);
await $("unknownExample").onclick();
assert(!$("terminalList").hidden);
assert.match($("mapTitle").textContent, /0 of 23/);
assert.match(panel.textContent, /432 possible maps/);
assert.match(panel.textContent, /12 of 23 signals in common/);
assert.match(panel.textContent, /7 choices from scratch/);
$("chooseMeaning").value = "scrap";
await $("chooseMeaning").onchange();
assert.equal(panel.dataset.question, "scrap");
await choose("Restmenge");
await choose("Back");
assert.equal(panel.dataset.question, "scrap");
$("chooseMeaning").value = "good";
await $("chooseMeaning").onchange();
await choose("Normalmenge");
await choose("Back");
assert.equal(panel.dataset.question, "good");
for (const label of [
  "Normalmenge",
  "Sperre · inverted",
  "KeineDaten · inverted",
  "BandFehler · inverted",
  "Licht",
  "Geprueft",
])
  await choose(label);
assert.equal(panel.dataset.question, "booked");
assert.match(panel.textContent, /Same inputs, different credited IDs/);
assert.match(panel.textContent, /Meldung223/);
assert.match(panel.textContent, /Laufend233/);
assert($("findCredit").disabled);
await choose("Meldung");
assert.equal(panel.dataset.question, "review");
assert.match(panel.textContent, /WartungConstant 0/);
assert.match(panel.textContent, /Two undisturbed orders passed/);
assert($("findCredit").disabled);
$("applyInferred").click();
assert(!$("findCredit").disabled);
assert.equal($("bind-booked").value, "MELDUNG");
assert.match($("generatedCode").textContent, /WARTUNG.value = 0/);
const probed = await $("findCredit").onclick();
assert(probed, $("intakeStatus").textContent);
assert.equal(probed.signature.ticket, 3);
assert.equal(probed.signature.credited, 2);
assert.deepEqual(
  JSON.parse(JSON.stringify(probed.mapping)),
  JSON.parse(fs.readFileSync("examples/independent/Weiche-signals.json", "utf8")),
);
await upload("sourceFile", "copy.st", sample("Weiche"));
assert($("terminalList").hidden);
assert.match($("sourceDetail").textContent, /Reused signal map/);
await $("inferMap").onclick();
await choose("Keep current choices except credited ID");
assert.equal(panel.dataset.question, "booked");
await choose("Close");
assert.equal($("bind-booked").value, "MELDUNG");
assert.equal(panel.textContent, "");
console.log(
  "Opaque first-scan inference, deliberate choices, disagreement, application, failure and map reuse passed",
);

await upload("file", "alternate.st", sample("SortLane"));
assert.match($("sourceHeading").textContent, /SortLane/);
const demo = await $("laneExample").onclick();
assert(demo, $("intakeStatus").textContent);
assert.equal(demo.signature.kind, "link");
assert.match($("creditDetail").textContent, /Even the final ID is correct/);
await upload("editedFile", "Edit.st", sample("SortLaneFixed"));
assert.match($("editStatus").textContent, /Passed.*162 \/ 162/);
const timer = await $("timerExample").onclick();
assert(timer, $("intakeStatus").textContent);
assert.equal(timer.job.lot, "GRG");
assert.equal(timer.search.shorter, 65);
assert.match($("stateSummary").textContent, /STARTFLANKE.M.*UNTERBRECHUNG.Q/);
assert.equal($("stateTrials").querySelectorAll("button").length, 6);
$("stateTrials").querySelector("button").click();
assert.match($("stateFields").textContent, /FREIERTAKT/);
assert.match($("introduceTrial").textContent, /Did not isolate/);
assert.equal($("bind-booked").value, "MELDUNG");
assert.match($("proposalText").textContent, /all 504 order checks/);
console.log(
  "Unmodified FB and PROGRAM, mapped output, signal discovery, original and edited replays checked",
);

const three = await $("logic0").onclick();
assert(three, $("intakeStatus").textContent);
assert.match($("stateScope").textContent, /through size 3/);
assert.equal($("stateTrials").querySelectorAll("button").length, 14);
const tied = await $("logic3").onclick();
assert(tied, $("intakeStatus").textContent);
assert.deepEqual(tied.original, three.original);
assert.deepEqual(tied.control, three.control);
assert.match($("stateSummary").textContent, /2 tested alternatives/);
console.log("Equal I/O challenge recovered a three-value exchange and tied single-value explanations");

// Start from the frozen source with no name matches or preloaded wiring.
// Its first scan deliberately ignores the contacts. The startup prefix
// belongs to the measurement only. A job is always run from reset.
const startup = "examples/independent/startup/FirstCycle/";
const late = fs.readFileSync(startup + "FirstCycle.st");
await upload("sourceFile", "unknown.st", late);
assert.equal($("declaredSource").textContent, late.toString());
assert.match($("mapTitle").textContent, /0 of 23/);
await $("inferMap").onclick();
assert.match(panel.textContent, /No exact first-scan match/);
assert($("findCredit").disabled && $("discoverOrder").disabled);
assert.equal($("startupCount").value, "1");
await $("retryStartup").onclick();
assert.match(panel.textContent, /1152 possible maps/);
assert.match(panel.textContent, /8 choices from scratch/);
assert.match(panel.textContent, /Keeps 288 possible maps/);
await $("commandPins").onclick();
assert.match(panel.textContent, /288 possible maps/);
for (const answer of [
  "W730",
  "W935 · inverted",
  "W498 · inverted",
  "W458 · inverted",
  "W910 · inverted",
  "W384",
])
  await choose(answer);
assert.equal(panel.dataset.question, "review");
assert($("discoverOrder").disabled);
$("applyInferred").click();
assert.equal($("bind-booked").value, "W924");
assert(!$("discoverOrder").disabled);
$("importLot").value = "GRGR";
$("importFault").value = "either";
assert.equal(await $("findCredit").onclick(), undefined);
assert.match($("intakeStatus").textContent, /No wrong-ticket credit/);
const discovered = await $("discoverOrder").onclick();
assert(discovered, $("intakeStatus").textContent);
assert.equal(discovered.source, late.toString());
assert.equal($("importLot").value, "GGGRG");
assert.equal(discovered.signature.ticket, 5);
assert.equal(discovered.signature.credited, 4);
assert.match($("orderEvidence").textContent, /31 orders tried.*243 timing tests/);
assert.match($("stateSummary").textContent, /INHIBITEDTICKS/);
assert.deepEqual(
  JSON.parse(JSON.stringify(discovered.mapping)),
  JSON.parse(fs.readFileSync(startup + "map.json", "utf8")),
);
const fromExample = await $("lateExample").onclick();
assert(fromExample, $("intakeStatus").textContent);
assert.equal(fromExample.job.lot, "GGGRG");
assert.equal(fromExample.job.scan, 9);
assert.equal(fromExample.signature.at, 3852);
assert.equal(fromExample.job.faults[0].span, 19);
assert.equal(fromExample.search.shorter, 189);
assert.match($("gradeOutcome").textContent, /exactly when ticket #4 is reject.*16 \/ 32/);
assert.match($("gradePatterns").textContent, /\*\*\*R\*/);
assert.match($("returnLabel").textContent, /Proposed edit/);
assert.match($("orderMap").textContent, /136,512 placements across 32 orders/);
assert.equal($("windowOrder").querySelectorAll("option").length, 32);
assert.match($("returnHeading").textContent, /2133 \/ 2133/);
assert.equal($("returnMatrix").querySelectorAll("button").length, 18);
$("passingOrder").click();
assert.match($("compareCredit").textContent, /GGGGG/);
$("nextCredit").click();
assert.match($("compareCredit").textContent, /GGGGG/);
$("clearOrder").click();
assert(!/GGGGG/.test($("compareCredit").textContent));
await upload("editedFile", "partial.st", fs.readFileSync("tests/fixtures/narrow-fix.st"));
assert.match($("editStatus").textContent, /Rejected.*162 \/ 162.*504 \/ 504.*56 \/ 64.*GGGRR/);
assert($("returnPanel").hidden);
const seven = fs.readFileSync("tests/fixtures/shifted-fix.st");
await upload("editedFile", "seven.st", seven);
assert.match($("editStatus").textContent, /Rejected.*64 \/ 64.*1044 \/ 2133/);
assert.match($("returnReading").textContent, /54 ms to 55 ms.*#5.*3,888 ms.*#4/);
assert.match($("returnTrace").textContent, /Prior inhibited scans/);
assert.match($("returnDifference").textContent, /inhibits the scan at 3,879 ms.*permit 1 → 0/);
assert.match($("returnKind-link").textContent, /1653 \/ 2133/);
$("returnKind-link").click();
assert.match($("returnLabel").textContent, /Link gap.*Other trigger/);
assert.equal($("returnKind-link").getAttribute("aria-pressed"), "true");
$("returnKind-pause").click();
assert.match($("returnTrace").textContent, /4 good · 1 reject/);
$("shorterPulse").click();
assert.match($("returnReading").textContent, /Pass at this duration/);
assert(!$("reduceRemaining"));
$("longerPulse").click();
assert.match($("returnReading").textContent, /Final counts still match/);
const child = await $("reduceRemaining").onclick();
assert(child, $("reductionStatus").textContent);
assert.equal(child.source, seven.toString());
assert.equal(child.job.faults[0].span, 55);
assert.equal(child.search.shorter, 1539);
$("followTrace").click();
assert.match($("nextTests").textContent, /IndexWord - 38/);
assert.match($("nextTests").textContent, /Regression HTML.*CI test/);
$("returnMatrix").querySelector("button").click();
assert.match($("returnPosition").textContent, /3,808 ms/);
assert.equal($("nextTests").textContent, "");
$("pulseWidth").value = "1";
$("pulseWidth").oninput();
assert($("shorterPulse").disabled);
const combined = fs.readFileSync("tests/fixtures/grade-delay.st");
await upload("editedFile", "combined.st", combined);
assert.match(
  $("editStatus").textContent,
  /Rejected.*2133 \/ 2133 pauses.*2133 \/ 2133 link gaps.*9,513.*GGGRR/,
);
assert.match($("returnReading").textContent, /54 ms to 55 ms.*3,879 ms.*#4/);
assert.match($("returnScope").textContent, /GGGRR/);
assert($("reduceRemaining"));
assert.match($("returnLabel").textContent, /Comparison order/);
$("windowOrder").querySelector("option").selected = true;
await $("windowOrder").onchange();
assert.match($("returnScope").textContent, /GGGRG/);
assert.match($("returnHeading").textContent, /2133 \/ 2133/);
assert(!$("reduceRemaining"));
$("pasteEdit").click();
$("candidateST").value = fs.readFileSync(startup + "engineer.st", "utf8");
const pending = $("runEdit").onclick();
for (let i = 0; i < 60 && !$("cancelEdit"); i++) await new Promise((resolve) => setTimeout(resolve, 10));
assert($("cancelEdit"));
$("cancelEdit").click();
await pending;
assert.match($("editStatus").textContent, /cancelled/);
assert($("returnPanel").hidden);
await upload("editedFile", "engineer.st", fs.readFileSync(startup + "engineer.st"));
assert.match($("editStatus").textContent, /Passed.*162 \/ 162/);
$("importFault").value = "link";
$("importFault").oninput();
assert.equal($("orderEvidence").textContent, "");
assert($("ticketResults").hidden);
const delayed = await $("discoverOrder").onclick();
assert(delayed, $("intakeStatus").textContent);
assert.equal(delayed.signature.at, 3879);
assert.equal(delayed.signature.lag.delay_ms, 54);
assert.equal(delayed.job.faults[0].span, 38);
assert.match($("gradeContrast").textContent, /Compare GGGRG with GGGGG/);
assert.match($("proposalText").textContent, /96 grade and timing combinations/);
assert.match($("orderEvidence").textContent, /123 timing tests/);
await upload("editedFile", "seven.st", seven);
assert.match($("editStatus").textContent, /Rejected.*96 \/ 96.*1653 \/ 2133/);
assert.match($("returnReading").textContent, /76 ms to 77 ms.*#5.*3,915 ms.*#4/);
assert.match($("returnDifference").textContent, /bus image sampled at 3,895 ms/);
const isolated = seven.toString().replace("InhibitedTicks >= 7", "InhibitedTicks = 5");
await upload("editedFile", "isolated.st", Buffer.from(isolated));
assert.match($("editStatus").textContent, /Rejected.*2133 \/ 2133 link gaps.*1971 \/ 2133 pauses/);
assert.match($("returnLabel").textContent, /Pause.*Other trigger/);
assert($("reduceRemaining"));
await upload("sourceFile", "isolated.st", Buffer.from(isolated));
assert.equal($("bind-booked").value, "W924");
$("importFault").value = "pause";
$("importFault").oninput();
assert.equal(await $("findCredit").onclick(), undefined);
assert.match($("intakeStatus").textContent, /100 targeted trials/);
const swept = await $("sweepReturn").onclick();
assert(swept, $("intakeStatus").textContent);
assert.equal(swept.signature.at, 3861);
assert.equal(swept.job.faults[0].span, 37);
assert.match($("orderEvidence").textContent, /657 placements/);
$("importLot").value = "GRGR";
$("importFault").value = "either";
$("sweepOrders").checked = true;
$("sweepOrders").oninput();
const allSearch = await $("sweepReturn").onclick();
assert(allSearch, $("intakeStatus").textContent);
assert.equal(allSearch.job.lot, "GGGRG");
assert.equal(allSearch.signature.at, 3861);
assert.match($("orderEvidence").textContent, /31 orders.*76317 placements/);
console.log("Adjacent milliseconds, standalone follow-up and narrow exposure discovery verified.");
console.log(
  "Unlabelled startup, confirmed command outputs, unknown-order discovery, late credit, link transfer and hand fix passed",
);

// Open the exported HTML in a fresh global context, without original studio state.
async function portableTest(packet, valid) {
  const html = CellTrial.portable(packet);
  const { document: doc, window: w } = parseHTML(html);
  const get = (id) => doc.getElementById(id);
  const context = vm.createContext({
    console,
    window: w,
    document: doc,
    atob,
    btoa,
    TextDecoder,
    TextEncoder,
    setTimeout,
    clearTimeout,
    URL,
    Blob,
  });
  const code = [...html.matchAll(/<script>([^]*?)<\/script>/g)];
  assert.equal(code.length, 12);
  assert(!html.includes(' src="'));
  for (const [, js] of code) {
    assert(html.includes("'sha256-" + crypto.createHash("sha256").update(js).digest("base64") + "'"));
    vm.runInContext(js, context);
  }
  for (
    let j = 0;
    j < 5000 && !get("testStart").hidden && !get("testStart").classList.contains("bad");
    j++
  )
    await new Promise((resolve) => setTimeout(resolve, 10));
  const msg = get("testStart").textContent;
  if (!valid) {
    assert.match(msg, /could not be reproduced/);
    assert(get("ticketResults").hidden);
    return;
  }
  assert(get("testStart").hidden, msg);
  assert(get("regression").hidden);
  assert.match(get("stateSummary").textContent, /SUSPENDED/);
  assert.match(get("creditHeadline").textContent, /Ticket #2 landed/);
  await doc.ondrop({
    preventDefault() {},
    dataTransfer: { files: [asFile("new.st", sample("SortLaneFixed"))] },
  });
  assert.match(get("editStatus").textContent, /Passed.*162 \/ 162/);
  assert.match(get("returnHeading").textContent, /1592 \/ 1592/);
  assert(!get("returnPanel").hidden);
}
await portableTest(demo, true);
demo.original.rows[0][3]++;
await portableTest(demo, false);
console.log(
  "Standalone HTML recompiled the inputs, accepted the independent fix and rejected a changed trace",
);
