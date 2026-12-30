/* Follow a wrong credit through a second, instrumented execution. This
 * instance sees only the frozen scan tape and has private memory. */
(() => {
  "use strict";
  const equal = (a, b) => JSON.stringify(a) === JSON.stringify(b);
  function recorder(doc) {
    const block = CellST.parse(doc.source, true),
      links = CellAdapter.bind(block, doc.mapping);
    const module = CellST.compile(block, links, doc.job.scan),
      rows = doc.original.rows;
    const watched = links.outputs.find((x) => x.role === 7).v;
    const timers = block.vars.filter((v) => v.scope === "VAR_TEMP");
    function replay(intervene = null) {
      const memory = new WebAssembly.Memory({ initial: 1, maximum: 1 });
      const io = new Int32Array(memory.buffer, 0, 23);
      const last = new Map(),
        conditions = new Map();
      let at = 0,
        reads = [],
        selectors = [],
        root = null,
        serial = 0,
        changed = false;
      let stale = 0,
        correct = true,
        intact = true,
        first = null;
      const observe = (siteId, value) => {
        if (++serial > 1000000)
          throw Error("Trace exceeds one million observations. Original simulation is unchanged.");
        if (intervene) {
          if (
            serial === intervene.serial &&
            siteId === intervene.id &&
            at === intervene.at &&
            value === intervene.value
          ) {
            changed = true;
            return 1 - value;
          }
          return value;
        }
        if (at > doc.signature.at) return value;
        if (siteId < 0) {
          const v = block.vars[-1 - siteId],
            prev = last.get(v.id);
          const origin =
            prev?.value === value
              ? prev
              : { kind: v.scope === "internal" ? "block" : "value", at, name: v.raw, value };
          if (!reads.includes(origin)) reads.push(origin);
          return value;
        }
        const s = block.sites[siteId];
        const node = {
          kind: s.kind,
          id: s.id,
          serial,
          at,
          text: s.text,
          line: s.line,
          value,
          reads,
          conditions: s.guards.map((id) => conditions.get(id)).filter(Boolean),
        };
        if (s.kind === "sel") {
          // The selector contributes to the enclosing expression, whose
          // dependency list also includes the selected data argument.
          node.reads = [];
          selectors.push(node);
          return value;
        }
        node.conditions.push(...selectors);
        selectors = [];
        reads = [];
        if (s.kind === "write") {
          const v = block.vars[s.target];
          node.name = v.raw;
          last.set(v.id, node);
        } else conditions.set(s.id, node);
        return value;
      };
      const plc = new WebAssembly.Instance(module, { cell: { memory, observe } });
      for (const r of rows) {
        at = r[0];
        io.set(r.slice(10, 24));
        if (!intervene && at <= doc.signature.at) {
          for (const v of timers) last.delete(v.id);
          for (const x of links.inputs) {
            const input = x.role === null ? x.value : r[10 + x.role];
            const v = x.v;
            last.set(v.id, {
              kind: x.role === null ? "constant" : "input",
              name: v.raw,
              role: CellAdapter.roles[x.role]?.key,
              value: x.inverted ? Number(!input) : input,
              at,
              sample: x.role === null || x.role < 2 || r[1] < 0 ? null : at - r[1],
            });
          }
        }
        if (plc.exports.scan(0, 0, 56) !== 0)
          throw Error("Instrumented replay exceeded the loop budget.");
        const y = Array.from(io.subarray(14));
        if (!intervene && !equal(y, r.slice(24)))
          throw Error("Trace instrumentation changed scan " + at + ".");
        if (!equal(y, r.slice(24)) && first === null) first = at;
        if (!equal(y.slice(0, 7), r.slice(24, 31)) || y[8] !== r[32]) intact = false;
        if (r[10] && r[11]) stale = r[23];
        if (y[7] !== stale) correct = false;
        if (at === doc.signature.at) root = last.get(watched.id);
      }
      return { root, changed, correct, intact, first, scans: rows.length };
    }
    return { replay, block, links };
  }
  const describe = ({ kind, at, sample, role, name, line, value, text }) => ({
    kind,
    at,
    sample,
    role,
    name,
    line,
    value,
    text,
  });
  function explain(doc) {
    const { replay } = recorder(doc),
      { root, scans } = replay();
    const row = doc.original.rows.find((r) => r[0] === doc.signature.at);
    const release = doc.original.events.find((e) => e[1] === "deposit" && e[2] === doc.signature.ticket);
    const base = {
      release: release[0],
      bin: release[3] ? "R" : "G",
      sample: row[0] - row[1],
      visible: row[23],
      scans,
      conditions: [],
      chain: [],
      experiments: [],
      truncated: false,
    };
    if (!root || root.value !== doc.signature.credited) return base;
    const todo = [root],
      seen = new Set(),
      guards = new Set();
    while (todo.length && seen.size < 20) {
      const item = todo.shift();
      if (seen.has(item)) continue;
      seen.add(item);
      base.chain.push({ ...describe(item), site: item.id });
      for (const guard of item.conditions || []) guards.add(guard);
      for (const origin of item.reads || []) todo.push(origin);
    }
    base.truncated = todo.length > 0;
    for (const g of guards) {
      if (base.conditions.length >= 24) {
        base.truncated = true;
        break;
      }
      base.conditions.push({ ...describe(g), operands: g.reads.map(describe) });
    }
    // Counterfactuals are interventions on a single evaluation, *never*
    // forced PLC outputs or plant events. Accept only when the entire tape
    // has the right IDs and every command, phase and counter stays unchanged.
    for (const g of [...(root.conditions || [])]
      .reverse()
      .filter((g) => g.kind === "if" || g.kind === "sel")
      .slice(0, 6)) {
      try {
        const r = replay(g);
        base.experiments.push({
          ...describe(g),
          first: r.first,
          flipped: r.changed,
          all_ids: r.correct,
          other_outputs: r.intact,
          isolates: r.correct && r.changed && r.intact,
        });
      } catch (error) {
        base.experiments.push({ ...describe(g), error: error.message, isolates: false });
      }
    }
    return base;
  }
  // A conventional unified patch, with context. Keep original line endings.
  function patch(file, original, changed) {
    const lines = (s) => s.match(/[^\n]*\n|[^\n]+$/g) || [];
    const a = lines(original),
      b = lines(changed);
    let i = 0,
      j = 0;
    while (i < a.length && a[i] === b[i]) i++;
    while (j < Math.min(a.length, b.length) - i && a.at(-j - 1) === b.at(-j - 1)) j++;
    const start = Math.max(0, i - 3),
      after = Math.max(0, j - 3);
    const part = (array, tag) =>
      array.map((x) => tag + x + (x.endsWith("\n") ? "" : "\n\\ No newline at end of file\n")).join("");
    const size = (array) => String(start + 1) + "," + (array.length - start - after);
    return (
      "--- a/" +
      file +
      "\n+++ b/" +
      file +
      "\n@@ -" +
      size(a) +
      " +" +
      size(b) +
      " @@\n" +
      part(a.slice(start, i), " ") +
      part(a.slice(i, a.length - j), "-") +
      part(b.slice(i, b.length - j), "+") +
      part(a.slice(a.length - j, a.length - after), " ")
    );
  }
  function suggest(doc, why) {
    return CellTrial.finish(suggestions(doc, why));
  }
  function* suggestions(doc, why = explain(doc)) {
    const { block, links } = recorder(doc),
      input = links.inputs.find((x) => x.role === 13);
    const tried = [],
      visited = new Set();
    if (!input) return { tried, reason: "No receipt input is bound." };
    for (const node of why.chain) {
      if (node.kind !== "write" || visited.has(node.site) || tried.length >= 6) continue;
      visited.add(node.site);
      const site = block.sites[node.site],
        v = block.vars[site.target];
      if (["BOOL", "TIME"].includes(v.type)) continue;
      const expression =
        v.type === input.v.type ? input.v.raw : input.v.type + "_TO_" + v.type + "(" + input.v.raw + ")";
      const src = doc.source;
      if (src.slice(site.rhs, site.end).toUpperCase() === expression.toUpperCase()) continue;
      const candidate = src.slice(0, site.rhs) + expression + src.slice(site.end);
      try {
        const result = yield* CellTrial.verification(doc, candidate);
        tried.push({
          line: site.line,
          expression,
          passed: result.passed,
          total: result.total,
          motion: result.motion,
        });
        if (result.accepted)
          return {
            tried,
            candidate,
            verdict: result,
            line: site.line,
            expression,
            patch: patch(block.name + ".st", src, candidate),
          };
      } catch (error) {
        tried.push({ line: site.line, expression, error: error.message });
      }
    }
    return {
      tried,
      reason: "No tested receipt substitution passed. Check your own change against the same trace.",
    };
  }
  // Exchange one naturally occurring private value just before the same
  // credit on two frozen input tapes. This diagnostic module is never
  // installed in the plant callback table. All ports, tied inputs, timers'
  // clocks, temporary variables and every mapped observation are excluded.
  function transfer(doc) {
    const block = CellST.parse(doc.source);
    const links = CellAdapter.bind(block, doc.mapping);
    const pins = new Set([...links.inputs, ...links.outputs].map((x) => x.v.id));
    const watches = block.vars
      .filter(
        (v) =>
          !pins.has(v.id) &&
          v.type !== "TIME" &&
          (v.scope === "VAR" || v.edgeMemory || (v.scope === "internal" && /\.(?:Q1?|CV)$/.test(v.key))),
      )
      .sort((a, b) => (a.key < b.key ? -1 : a.key > b.key ? 1 : 0));
    const module = CellST.compile(block, links, doc.job.scan, watches);
    const target = doc.signature;
    const tapes = [doc.control, doc.original];
    const indices = tapes.map((t) => t.rows.findIndex((r) => r[10] && r[11] && r[23] === target.ticket));
    if (indices.includes(-1) || tapes[1].rows[indices[1]][0] !== target.at)
      throw Error("Missing matched receipt scans.");
    function run(side, positions = [], donor = null) {
      const memory = new WebAssembly.Memory({ initial: 1, maximum: 1 });
      const io = new Int32Array(memory.buffer, 0, 23);
      const state = new WebAssembly.Instance(module, { cell: { memory } }).exports;
      let snapshot,
        first = null,
        different = 0,
        expected = 0,
        correct = true,
        other = true,
        posted = null;
      for (const [index, r] of tapes[side].rows.entries()) {
        if (index === indices[side]) {
          snapshot = watches.map((_, i) => state["local" + i].value);
          for (const i of positions) state["local" + i].value = donor[i];
        }
        io.set(r.slice(10, 24));
        if (state.scan(0, 0, 56) !== 0) throw Error("Loop budget exhausted during state comparison.");
        const y = Array.from(io.subarray(14));
        if (r[10] && r[11]) expected = r[23];
        if (y[7] !== expected) correct = false;
        if (y.some((word, i) => word !== r[24 + i] && i !== 7)) other = false;
        if (index === indices[side]) posted = y[7];
        if (!equal(y, r.slice(24))) {
          if (first === null) first = r[0];
          different++;
        }
      }
      if (!positions.length) {
        if (different) throw Error("State observation changed the reference outputs.");
        return snapshot;
      }
      return {
        first_ms: first,
        changed_scans: different,
        credited: posted,
        all_ids: correct,
        other_outputs: other,
      };
    }
    const good = run(0),
      bad = run(1);
    const delta = watches.flatMap((_, i) => (good[i] !== bad[i] ? [i] : []));
    function attempt(positions) {
      const changes = positions.map((i) => ({
        field: watches[i].key,
        healthy: good[i],
        incident: bad[i],
      }));
      try {
        const restore = run(1, positions, good),
          introduce = run(0, positions, bad);
        const passes = restore.all_ids && restore.other_outputs && restore.first_ms === target.at;
        const reproduces =
          introduce.other_outputs &&
          introduce.credited === target.credited &&
          introduce.first_ms === tapes[0].rows[indices[0]][0];
        return { changes, restore, introduce, bidirectional: passes && reproduces };
      } catch (error) {
        return { changes, error: error.message, bidirectional: false };
      }
    }
    const rows = delta.slice(0, 24).map((i) => attempt([i]));
    // Finish a cardinality level before stopping so equal-size
    // explanations survive. A timer and a remembered edge can jointly
    // explain a transfer even if neither suffices on its own.
    const limit = delta.length <= 6 ? delta.length : delta.length <= 10 ? 2 : 1;
    let pairCount = 0;
    function level(start, remaining, chosen) {
      if (!remaining) {
        rows.push(attempt(chosen));
        if (chosen.length === 2) pairCount++;
        return;
      }
      for (let i = start; i <= delta.length - remaining; i++)
        level(i + 1, remaining - 1, [...chosen, delta[i]]);
    }
    for (let size = 2; size <= limit && !rows.some((r) => r.bidirectional); size++) level(0, size, []);
    return {
      ticket: target.ticket,
      healthy_ms: tapes[0].rows[indices[0]][0],
      incident_ms: target.at,
      private_words: watches.length,
      differences: delta.length,
      pairs: pairCount,
      tests: rows,
    };
  }
  globalThis.CellCauses = Object.freeze({ explain, suggest, suggestions, patch, transfer });
})();
