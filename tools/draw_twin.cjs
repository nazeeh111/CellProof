// Render the actual archived scan using the studio geometry and the WebAssembly station.
const { createCanvas, GlobalFonts } = require("@napi-rs/canvas");
const fs = require("node:fs");
global.window = { devicePixelRatio: 2 };
GlobalFonts.registerFromPath("studio/fonts/PlexSans-Medium.woff2", "IBM Plex Sans");
require("../studio/assembly.js");
require("../studio/programs.js");
require("../studio/engine.js");
require("../studio/scene.js");
const incident = CellData.incidents[0];
const run = CellSim.replay(incident.variants[0], incident.case);
const row = run.rows.find((r) => r[0] === incident.failure.ms);
const canvas = createCanvas(1672, 824);
canvas.clientWidth = 836;
canvas.clientHeight = 412;
Twin.draw(canvas, row, run.events, run.case.lot, 0.58);
fs.writeFileSync("docs/cell.png", canvas.toBuffer("image/png"));
