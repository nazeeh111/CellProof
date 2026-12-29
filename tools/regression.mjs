#!/usr/bin/env node
/* Read regressions as inert data. No source or script from a supplied HTML
 * page is evaluated by this runner. Node 18+ and no package dependencies. */
import { readFileSync, statSync, mkdirSync, writeFileSync, existsSync } from "node:fs";
import { join } from "node:path";
import { parseArgs } from "node:util";
import "../studio/programs.js";
import "../studio/engine.js";
import "../studio/structured.js";
import "../studio/adapter.js";
import "../studio/trial.js";
import "../studio/causes.js";

const read = (path, max = 262144) => {
  if (statSync(path).size > max) throw Error("File exceeds " + max + " bytes.");
  return new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(readFileSync(path));
};
const json = (x) => JSON.stringify(x, null, 2) + "\n";
const help = [
  "Read declarations and suggest bindings",
  "  node tools/regression.mjs map controller.st",
  "Find a wrong credit and write a new local directory",
  "  node tools/regression.mjs find controller.st out/incident [--map signals.json] [--kind pause|link|either] [--lot GRGR] [--job case.json]",
  "Reproduce, or recompile an edit on the frozen map and check its behavior",
  "  node tools/regression.mjs check regression.html|record.json [candidate.st]",
].join("\n");
function pathset(dir, entries) {
  if (existsSync(dir)) throw Error("Choose a new output directory to preserve existing work.");
  mkdirSync(dir, { recursive: true, mode: 0o700 });
  for (const [name, data] of Object.entries(entries))
    writeFileSync(join(dir, name), data, { flag: "wx", mode: 0o600 });
}
function diagnose(doc) {
  const why = CellCauses.explain(doc),
    edit = CellCauses.suggest(doc, why);
  const sim = CellAdapter.setup(doc.source, doc.mapping);
  const transfer = edit.verdict?.transport || CellTrial.transfer(sim, doc);
  const native = CellAdapter.adapter(sim.block, doc.mapping);
  const files = {
    "record.json": JSON.stringify(doc) + "\n",
    "signals.json": json(doc.mapping),
    "adapter.c": native,
    [sim.block.name + ".st"]: doc.source,
    "regression.html": CellTrial.portable(doc),
    "regression.mjs": CellTrial.runner(doc),
    "decisions.json": json(why),
    "state.json": json(CellCauses.transfer(doc)),
    "timing.json": json(transfer),
    "attempts.json": json(edit.tried),
  };
  if (edit.candidate) {
    files[sim.block.name.toLowerCase() === "proposed" ? "controller-fix.st" : "proposed.st"] = edit.candidate;
    files["controller.patch"] = edit.patch;
    files["verdict.json"] = json(edit.verdict);
  }
  return files;
}
async function main() {
  const { values, positionals } = parseArgs({
    allowPositionals: true,
    options: Object.fromEntries(["map", "lot", "job", "kind"].map((k) => [k, { type: "string" }])),
  });
  const [mode, path, arg] = positionals;
  if (!path || positionals.length > 3 || (mode !== "find" && Object.keys(values).length)) throw Error(help);
  if (mode === "map" && !arg) {
    const block = CellST.parse(read(path));
    console.log(json(CellAdapter.propose(block)).trimEnd());
    for (const v of block.ports) console.error(v.scope, v.raw, v.type);
    return;
  }
  if (mode === "find" && arg) {
    const map = values.map ? CellTrial.read(read(values.map)) : null;
    const job = values.job ? CellTrial.read(read(values.job)) : {};
    if (values.lot) job.lot = values.lot;
    const plc = CellAdapter.setup(read(path), map);
    const doc = await CellTrial.search(plc, { job, kind: values.kind });
    const files = diagnose(doc);
    pathset(arg, files);
    console.log(
      json({
        signature: doc.signature,
        job: doc.job,
        reduction: doc.search,
        proposal: !!files["proposed.st"],
        directory: arg,
      }),
    );
    return;
  }
  if (mode === "check") {
    const doc = await CellTrial.reproduce(CellTrial.read(read(path, 5000000)));
    if (!arg) {
      console.log(json({ reproduced: doc.signature }));
      return;
    }
    const r = CellTrial.verify(doc, read(arg));
    console.log(json(r));
    if (!r.accepted) process.exitCode = 1;
    return;
  }
  throw Error(help);
}
main().catch((error) => {
  console.error(error.message);
  process.exitCode = 2;
});
