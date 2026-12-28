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
    return Object.fromEntries([...this.querySelectorAll("[name]")].map((e) => [e.getAttribute("name"), e]));
  },
});
const vm = require("node:vm");
const crypto = require("node:crypto");
const assert = require("node:assert/strict");
const files = [...html.matchAll(/<script>([^]*?)<\/script>/g)];
assert.equal(files.length, 8);
for (const [, s] of files) {
  const hash = crypto.createHash("sha256").update(s).digest("base64");
  assert(html.includes("'sha256-" + hash + "'"));
  vm.runInThisContext(s);
}
await document.fonts.ready;
assert.equal($("ledger").textContent, "Good121Reject000Total121");
assert.equal(document.querySelectorAll(".windows button").length, 14);
assert.equal(Object.keys(OfflineFiles).length, 29);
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
const loss = CellData.comparisons.cases.beam.findIndex((d) => d[0] === 1215 && d[2] === 120 && d[3] === 15);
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
console.log("All single-file comparison checks passed");
