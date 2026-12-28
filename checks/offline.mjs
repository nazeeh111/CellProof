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
assert.equal(files.length, 6);
for (const [, s] of files) {
  const hash = crypto.createHash("sha256").update(s).digest("base64");
  assert(html.includes("'sha256-" + hash + "'"));
  vm.runInThisContext(s);
}
await document.fonts.ready;
assert.equal($("ledger").textContent, "Good121Reject000Total121");
assert.equal(document.querySelectorAll(".windows button").length, 14);
assert.equal(Object.keys(OfflineFiles).length, 27);
for (const [k, value] of Object.entries(OfflineFiles))
  assert.deepEqual(Buffer.from(value, "base64"), fs.readFileSync("studio/" + k));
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
console.log("All single-file comparison checks passed");
