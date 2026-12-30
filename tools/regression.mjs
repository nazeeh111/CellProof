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
import "../studio/inference.js";
import "../studio/trial.js";
import "../studio/return.js";
import "../studio/orders.js";
import "../studio/causes.js";

const read = (path, max = 262144) => {
  if (statSync(path).size > max) throw Error("File exceeds " + max + " bytes.");
  return new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(readFileSync(path));
};
const json = (x) => JSON.stringify(x, null, 2) + "\n";
const help = [
  "Read declarations and suggest bindings",
  "  node tools/regression.mjs map controller.st",
  "Explore behavior without name hints and optionally compare a reviewed map",
  "  node tools/regression.mjs infer controller.st [signals.json] [--empty-scans 1]",
  "Find a wrong credit and write a new local directory",
  "  node tools/regression.mjs find controller.st out/incident [--map signals.json] [--kind pause|link|either] [--lot GRGR | --orders] [--job case.json] [--sweep]",
  "Reproduce, or recompile an edit on the frozen map and check its behavior",
  "  node tools/regression.mjs check regression.html|record.json [candidate.st [--follow-up new-directory]]",
].join("\n");
// Keep the joint possibilities. Marginal choices alone would also
// admit mappings that cannot hold together. The last column indexes
// the constant assignments. All columns are zero-based.
function relation(maps, alternatives) {
  const roles = Object.keys(alternatives);
  const ties = [...new Set(maps.map((m) => JSON.stringify(m.constants)))];
  const rows = maps.map((m) => {
    const indexes = roles.map((k) =>
      alternatives[k].findIndex((p) => p.name === m.signals[k].name && p.invert === m.signals[k].invert),
    );
    indexes.push(ties.indexOf(JSON.stringify(m.constants)));
    return indexes;
  });
  return { roles, constants: ties.map((x) => JSON.parse(x)), rows };
}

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
    "grade-context.json": json(CellTrial.gradeContext(doc)),
    "state.json": json(CellCauses.transfer(doc)),
    "timing.json": json(transfer),
    "attempts.json": json(edit.tried),
  };
  if (edit.candidate) {
    files[sim.block.name.toLowerCase() === "proposed" ? "controller-fix.st" : "proposed.st"] =
      edit.candidate;
    files["controller.patch"] = edit.patch;
    files["verdict.json"] = json(edit.verdict);
  }
  return files;
}
async function main() {
  const { values, positionals } = parseArgs({
    allowPositionals: true,
    options: {
      ...Object.fromEntries(
        ["map", "lot", "job", "kind", "empty-scans", "follow-up"].map((k) => [k, { type: "string" }]),
      ),
      orders: { type: "boolean" },
      sweep: { type: "boolean" },
    },
  });
  const [mode, path, arg] = positionals;
  const options =
    mode === "find"
      ? ["map", "lot", "job", "kind", "orders", "sweep"]
      : mode === "infer"
        ? ["empty-scans"]
        : mode === "check" && arg
          ? ["follow-up"]
          : [];
  if (!path || positionals.length > 3 || Object.keys(values).some((k) => !options.includes(k)))
    throw Error(help);
  if (mode === "map" && !arg) {
    const block = CellST.parse(read(path));
    console.log(json(CellAdapter.propose(block)).trimEnd());
    for (const v of block.ports) console.error(v.scope, v.raw, v.type);
    return;
  }
  if (mode === "infer") {
    const block = CellST.parse(read(path));
    const job = { ...CellData.defaults, lot: "GRGR" };
    const prefix = values["empty-scans"] ?? "0";
    if (!/^[0-8]$/.test(prefix)) throw Error("Choose zero to eight empty startup scans.");
    const { scans, maps } = await CellInference.infer(block, job.scan, undefined, +prefix);
    const result = {
      format: "cellproof.mapping.v1",
      pou: block.name,
      period_ms: job.scan,
      first_scans: scans,
      default_questions: CellInference.prompts(maps),
      ...CellInference.summary(maps),
      caution:
        "The first-scan response model cannot identify the actual wires. Review the diagram and the credited field.",
    };
    if (+prefix) {
      delete result.first_scans;
      result.empty_scans = +prefix;
      result.measured_images = scans;
      result.caution =
        "Startup probes use artificial images. Production checks restart from the original state. Review every connection.";
    }
    const explicit = CellInference.commandPins(block, maps);
    if (explicit.length && explicit.length < maps.length)
      result.declared_commands = {
        remaining: explicit.length,
        default_questions: CellInference.prompts(explicit),
      };
    result.joint = relation(maps, result.uncertain);
    if (arg) {
      const known = CellTrial.read(read(arg));
      CellAdapter.bind(block, known);
      const compatible = CellInference.retain(maps, known, true);
      result.review = {
        matches: CellInference.retain(maps, known).length,
        possible_credits: compatible.map((m) => m.signals.booked.name),
        controls: CellInference.control(block, known, job),
      };
      if (compatible.length > 1)
        result.review.comparison = await CellInference.distinguish(block, compatible, job);
    }
    console.log(json(result).trimEnd());
    return;
  }
  if (mode === "find" && arg) {
    const map = values.map ? CellTrial.read(read(values.map)) : null;
    const job = values.job ? CellTrial.read(read(values.job)) : {};
    if (values.lot) job.lot = values.lot;
    const plc = CellAdapter.setup(read(path), map);
    if (values.orders && values.lot !== undefined) throw Error("Use either --orders or --lot.");
    const discovery = values.sweep
      ? await CellWindow.find(plc, { job, kind: values.kind, orders: values.orders })
      : values.orders
        ? await CellOrders.search(plc, { job, kind: values.kind })
        : null;
    const logName = values.sweep ? "timing-search.json" : "order-search.json";
    if (discovery && !discovery.doc) {
      pathset(arg, { [logName]: json(discovery.log) });
      console.log(
        values.sweep
          ? "No matching wrong ID over " + discovery.log.placements + " return placements."
          : CellOrders.describe(discovery.log),
      );
      process.exitCode = 1;
      return;
    }
    const doc = discovery ? discovery.doc : await CellTrial.search(plc, { job, kind: values.kind });
    const files = diagnose(doc);
    if (discovery) files[logName] = json(discovery.log);
    pathset(arg, files);
    console.log(
      json({
        ...(values.sweep
          ? {
              timing_search: {
                orders: discovery.log.orders.length,
                placements: discovery.log.placements,
                hit: discovery.log.hit,
              },
            }
          : discovery
            ? { order_search: CellOrders.describe(discovery.log) }
            : {}),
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
    const source = read(arg);
    const r = CellTrial.verify(doc, source);
    const target = values["follow-up"];
    const grid = Object.values(r.windows || {}).find((g) => g.remaining_wrong);
    const other = r.crossed?.first;
    if (target && (grid || other?.edit === "wrong")) {
      const sketch = grid
        ? CellWindow.template(doc, grid.kind)
        : CellWindow.onOrder(doc, other.job.lot, other.job.faults[0].kind);
      const next = await CellWindow.reduce(
        sketch,
        source,
        grid ? CellWindow.example(sketch, grid) : other.job.faults[0],
      );
      pathset(target, diagnose(next));
      r.follow_up = {
        directory: target,
        initial: next.initial,
        job: next.job,
        signature: next.signature,
      };
    }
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
