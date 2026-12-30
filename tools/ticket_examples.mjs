/* Regenerate only the repository's explicitly named illustration sources.
 * User imports, browser state and the working directory are never inventoried. */
import assert from "node:assert/strict";
import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import "../studio/programs.js";
import "../studio/engine.js";
import "../studio/structured.js";
import "../studio/adapter.js";
import "../studio/trial.js";
import "../studio/return.js";
import "../studio/causes.js";

const root = process.argv[2] || "out/ticket-examples";
const input = (name) => readFileSync("examples/independent/" + name, "utf8");
const examples = [
  ["ParcelStation", "pause", "GRGR"],
  ["SortLane", "link", "GRGR"],
  ["Weiche", "pause", "GRGRR", "Weiche-signals.json"],
];
const plain = (x) => JSON.stringify(x, null, 2) + "\n";
mkdirSync(join(root, "regressions"), { recursive: true });
for (const [name, kind, lot, signals] of examples) {
  const base = join(root, name);
  mkdirSync(base, { recursive: true });
  const source = input(name + ".st");
  const mapping = signals ? JSON.parse(input(signals)) : null;
  const plc = CellAdapter.setup(source, mapping);
  const doc = await CellTrial.search(plc, { kind, job: { lot } });
  const why = CellCauses.explain(doc);
  const suggestion = CellCauses.suggest(doc, why);
  assert(suggestion.candidate);
  assert(suggestion.verdict.accepted);
  assert(why.experiments.some((g) => g.isolates));
  const write = (target, bytes) => writeFileSync(join(base, target), bytes);
  write("signals.json", plain(doc.mapping));
  write("adapter.c", CellAdapter.adapter(plc.block, doc.mapping));
  write("record.json", JSON.stringify(doc) + "\n");
  write("decisions.json", plain(why));
  write("state.json", plain(CellCauses.transfer(doc)));
  write("proposed.st", suggestion.candidate);
  write("controller.patch", suggestion.patch);
  // Full verdict rows are regenerated from native execution separately.
  const { tests, transport, orders, grades, windows, window_replays, crossed, ...summary } =
    suggestion.verdict;
  for (const mode of ["pause", "link"])
    assert(
      windows[mode].total > 0 &&
        windows[mode].passed === windows[mode].total &&
        window_replays[mode] > 0,
    );
  assert(crossed.complete && !crossed.first);
  write("crossed.json", plain(crossed));
  write("windows.json", plain(windows));
  assert.equal(orders.passed, 504);
  assert.equal(grades.passed, grades.total);
  write("grades.json", plain({ comparison: CellTrial.gradeContext(doc), verification: grades }));
  write("local.json", plain({ ...summary, transfer: transport.cells }));
  const stem = join(root, "regressions", name + "-" + kind);
  writeFileSync(stem + ".html", CellTrial.portable(doc));
  writeFileSync(stem + ".mjs", CellTrial.runner(doc));
  console.log(name, "mapped", doc.signature, "candidate passed", tests.length);
}
