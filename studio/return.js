/* A repair can move a timing fault outside the original regression.
 * Cover every integer placement in the release-to-return interval.
 * See docs/return-window.md for the grouping argument and its limits.
 */
(() => {
  "use strict";
  function bounds(doc) {
    const ticket = doc.signature.ticket;
    const release = doc.control.events.find((e) => e[1] === "deposit" && e[2] === ticket)[0];
    const eligible = doc.control.rows.find((r) => r[10] && r[11] && r[23] === ticket)[0];
    const duration = doc.job.cycle + doc.job.mismatch * (1 + (ticket % 3)) * 23;
    const end = release + Math.floor((3 * duration) / 10);
    const home = doc.control.events.find((e) => e[1] === "home" && e[2] === ticket)[0];
    if (!(release < eligible && release + 1 < end && end <= home)) throw Error("Invalid return stroke.");
    return { kind: doc.signature.kind, ticket, release_ms: release, eligible_ms: eligible, end_ms: end };
  }
  // The plant samples before HOME is applied. Through the end of this
  // interval the healthy history therefore supplies the sampling clock.
  function clock(doc, b) {
    const c = doc.job;
    if (b.kind === "pause") {
      const a = [];
      for (let t = 0; t < b.end_ms; t += c.scan) if (t > b.release_ms) a.push(t);
      return a;
    }
    const home = doc.control.events.filter((e) => e[1] === "home").map((e) => e[0]);
    let id = 1;
    const samples = [];
    for (let t = c.offset; t < b.end_ms;) {
      while (id <= home.length && home[id - 1] < t) id++;
      if (t > b.release_ms) samples.push(t);
      t += c.bus + (c.mismatch ? (7 * t + 3 * id) % 5 : 0);
    }
    return samples;
  }

  // Count powered milliseconds actually removed while the arm is still
  // busy. A pause between two scans may be invisible to the PLC yet delay
  // HOME. Compute the two command histories separately on the same mask.
  function stroke(trace, b) {
    const { scan, tx } = trace.case;
    const prefix = new Int32Array(b.end_ms - b.release_ms);
    for (let t = b.release_ms + 1; t < b.end_ms; t++) {
      const issued = Math.floor((t - tx) / scan);
      const i = t - b.release_ms;
      prefix[i] =
        prefix[i - 1] +
        Number(issued >= 0 && !!(trace.flat ? trace.flat[issued * 33 + 25] : trace.rows[issued][25]));
    }
    return (f) => prefix[f.at + f.span - b.release_ms - 1] - prefix[f.at - b.release_ms - 1];
  }
  function status(control, r) {
    if (r.pass) return "pass";
    return CellTrial.hit(control, r) ? "wrong" : r.audit.failures || "ledger";
  }
  function probe(plc, fix, doc, control, f) {
    const job = { ...doc.job, faults: [f] };
    const a = CellTrial.evaluate(plc, job),
      b = CellTrial.evaluate(fix, job);
    const tape = fix.tape(job, a.trace.rows);
    const same =
      JSON.stringify(a.trace.events) === JSON.stringify(b.trace.events) &&
      b.trace.rows.every(
        (r, i) =>
          r.every((v, k) => (k >= 29 && k <= 31) || v === a.trace.rows[i][k]) &&
          tape[i].every((v, k) => v === r[k + 24]),
      );
    const claim = b.ledger.claims.find((c) => c.ticket === doc.signature.ticket);
    return {
      a,
      b,
      result: {
        original: status(control, a),
        edit: same ? status(control, b) : "motion",
        home_ms: b.audit.home,
        limit_ms: b.audit.limit,
        at_ms: claim?.at ?? null,
        credited: claim?.credited ?? null,
        final: b.ledger.final,
        physical: b.ledger.physical,
      },
    };
  }
  function setup(doc, source) {
    const plc = CellAdapter.setup(doc.source, doc.mapping);
    return {
      plc,
      fix: CellAdapter.setup(source, doc.mapping),
      control: CellTrial.evaluate(plc, { ...doc.job, faults: [] }),
    };
  }
  function fault(doc, at, span) {
    const b = bounds(doc);
    if (
      !Number.isInteger(at) ||
      !Number.isInteger(span) ||
      at <= b.release_ms ||
      at > b.eligible_ms ||
      span < 1 ||
      at + span > b.end_ms
    )
      throw Error("Outside this receipt's return window.");
    return { kind: b.kind, at, span };
  }

  // Group by suppressed samples (link) or inhibited scans (pause).
  // For a pause, also match the loss of effective servo time. Iterate
  // shortest first so each group's first deadline is the tightest.
  function* placements(doc, b, run) {
    const ticks = clock(doc, b),
      groups = new Map();
    for (let span = 1; span < b.end_ms - b.release_ms; span++) {
      for (let at = b.release_ms + 1; at <= b.eligible_ms && at + span <= b.end_ms; at++) {
        const f = { kind: b.kind, at, span };
        const key = ticks.filter((t) => at <= t && t < at + span).join(",");
        let group = groups.get(key),
          point;
        if (!group) {
          point = run(f);
          const losses =
            b.kind === "pause" ? [point.a, point.b].filter(Boolean).map((r) => stroke(r.trace, b)) : [];
          group = { outcomes: new Map(), refine: (g) => losses.map((count) => count(g)).join("/") };
          groups.set(key, group);
        }
        const index = group.refine(f);
        if (!group.outcomes.has(index)) {
          point ||= run(f);
          // The time allowance increases with width. Never propagate
          // a possible timeout to a wider member of this class.
          if ([point.a, point.b].every((r) => !r?.audit.home || r.audit.home <= r.audit.limit))
            group.outcomes.set(index, point.result);
        }
        yield { f, value: point ? point.result : group.outcomes.get(index), point };
      }
    }
  }

  // A seeded regression certifies the selected exposure directly. Neither
  // the sparse probe list nor a proposed repair selects its replacement.
  async function reduce(doc, source, f, update) {
    const seed = fault(doc, f.at, f.span);
    if (seed.kind !== f.kind) throw Error("Different interruption type.");
    return CellTrial.search(
      CellAdapter.setup(source, doc.mapping),
      { job: doc.job, kind: f.kind, seed },
      update,
    );
  }
  async function find(plc, settings = {}, update = () => {}) {
    const job = { ...CellData.defaults, ...settings.job, faults: [] };
    const kind = settings.kind || "either";
    const all = !!settings.orders;
    if (!["either", "pause", "link"].includes(kind) || (!all && !/^[GR]{2,6}$/.test(job.lot)))
      throw Error("Choose a pause or a link gap and a two to six piece order.");
    const log = {
      format: "cellproof.windows.v1",
      job,
      kind,
      all,
      placements: 0,
      simulations: 0,
      orders: [],
      windows: [],
    };
    if (all) delete log.job.lot;
    const original = plc.executable(job.scan);
    // Finish the last receipt on each order before trying earlier ones.
    // This ordering usually rules out short work orders without revisiting
    // the same prefix repeatedly. A failed control is never a diagnosis.
    const lots = all ? [...CellOrders.lots()] : [job.lot];
    for (const finalOnly of all ? [true, false] : [null]) {
      for (const [index, lot] of lots.entries()) {
        const c = { ...job, lot };
        const control = CellTrial.evaluate(plc, c);
        log.simulations++;
        if (finalOnly !== false) log.orders.push({ lot, healthy: control.pass });
        if (!control.pass) {
          if (!all) throw Error("The undisturbed job failed. Check the map and source first.");
          await update({ step: "sweep", lot, orders: index + 1, simulations: log.simulations });
          continue;
        }
        const first = lot.length - (finalOnly === false ? 1 : 0);
        for (let ticket = first; ticket >= (finalOnly ? first : 1); ticket--) {
          for (const mode of kind === "either" ? ["pause", "link"] : [kind]) {
            const template = { job: c, control: control.trace, signature: { kind: mode, ticket } };
            const b = bounds(template),
              stats = { lot, ...b, placements: 0, simulations: 0 };
            log.windows.push(stats);
            const run = (f) => {
              const trial = { ...c, faults: [f] };
              const a = CellSim.custom(original, trial, "receipt");
              if (!a.trace)
                return { a: { audit: a.audit, trace: { case: trial, flat: a.flat } }, result: null };
              a.ledger = CellTrial.inspect(a.trace);
              return { a, result: CellTrial.hit(control, a) };
            };
            for (const { f, value, point } of placements(template, b, run)) {
              stats.placements++;
              log.placements++;
              if (point) {
                stats.simulations++;
                log.simulations++;
                if (log.simulations % 48 === 0)
                  await update({
                    step: "sweep",
                    ticket,
                    ...(all ? { lot, orders: index + 1 } : {}),
                    placements: log.placements,
                    simulations: log.simulations,
                  });
              }
              if (value?.ticket === ticket) {
                log.hit = { lot, ticket, ...f };
                const doc = await CellTrial.search(plc, { job: c, kind: mode, seed: f }, update);
                return { doc, log };
              }
            }
          }
        }
      }
    }
    return { doc: null, log };
  }

  function compare(plc, fix, doc, control) {
    const b = bounds(doc);
    const last = Math.min(b.eligible_ms, b.end_ms - 1);
    const rows = Array.from({ length: last - b.release_ms }, (_, i) => ({
      at: b.release_ms + 1 + i,
      runs: [],
    }));
    let total = 0,
      passed = 0,
      original_wrong = 0,
      remaining_wrong = 0,
      regressions = 0,
      replays = 0;
    let first = null,
      at_recorded_start = null;
    const run = (f) => probe(plc, fix, doc, control, f);
    for (const { f, value, point } of placements(doc, b, run)) {
      const { at, span } = f;
      if (point) replays++;
      const { original, edit } = value;
      total++;
      if (original === "wrong") original_wrong++;
      if (edit === "wrong") remaining_wrong++;
      if (original === "pass" && edit !== "pass") regressions++;
      if (edit === "pass") passed++;
      else if (!first || (!at_recorded_start && at === doc.job.faults[0].at)) {
        // Include the actual limit for this failure, never the
        // representative's potentially different outage allowance.
        const exact = point ?? probe(plc, fix, doc, control, f);
        if (!point) replays++;
        const entry = { job: exact.b.trace.case, ...exact.result };
        first ??= entry;
        if (at === doc.job.faults[0].at) at_recorded_start = entry;
      }
      const row = rows[at - b.release_ms - 1];
      const lastRun = row.runs.at(-1);
      if (lastRun && lastRun[2] === original && lastRun[3] === edit) lastRun[1] = span;
      else row.runs.push([span, span, original, edit]);
    }
    if (!total) throw Error("Empty return window.");
    return {
      report: {
        ...b,
        total,
        passed,
        original_wrong,
        remaining_wrong,
        regressions,
        first,
        at_recorded_start,
        rows,
      },
      replays,
    };
  }
  function order(doc) {
    return doc.signature.kind === "pause" ? ["pause", "link"] : ["link", "pause"];
  }
  // Only a schedule template. The recorded traces and the attested case
  // used by reproduce() remain unchanged.
  function template(doc, kind) {
    return {
      job: { ...doc.job, faults: [{ ...doc.job.faults[0], kind }] },
      control: doc.control,
      mapping: doc.mapping,
      source: doc.source,
      signature: { ticket: doc.signature.ticket, kind },
    };
  }
  function both(plc, fix, doc, control) {
    const reports = {},
      replays = {};
    for (const kind of order(doc)) {
      const r = compare(plc, fix, template(doc, kind), control);
      reports[kind] = r.report;
      replays[kind] = r.replays;
    }
    return { reports, replays, passed: Object.values(reports).every((r) => r.passed === r.total) };
  }
  // Complete the product of workpiece grades and return placements. The
  // two original-order maps already cover that word, so skip it here.
  // Stop at the first failed combination and rerun with full diagnostics.
  function* cross(plc, fix, doc, lots) {
    const report = { complete: false, checked: 0, first: null, orders: [] };
    const period = doc.job.scan;
    const before = plc.executable(period),
      after = fix.executable(period);
    let executions = 0;
    for (const lot of lots) {
      if (lot === doc.job.lot) continue;
      const job = { ...doc.job, lot };
      const control = CellTrial.evaluate(plc, { ...job, faults: [] });
      const entry = { lot };
      report.orders.push(entry);
      for (const kind of ["pause", "link"]) {
        const sketch = template({ ...doc, job, control: control.trace }, kind);
        const b = bounds(sketch);
        Object.assign(entry, {
          release_ms: b.release_ms,
          eligible_ms: b.eligible_ms,
          end_ms: b.end_ms,
          [kind]: 0,
        });
        const run = (f) => CellSim.pair(before, after, { ...job, faults: [f] });
        for (const { f, value, point } of placements(sketch, b, run)) {
          report.checked++;
          entry[kind]++;
          if (!value) {
            const exact = probe(plc, fix, sketch, control, f);
            if (exact.result.edit === "pass") throw Error("Failed cross-check did not reproduce.");
            report.first = { job: exact.b.trace.case, ...exact.result };
            return report;
          }
          if (point && ++executions % 48 === 0) yield { step: "cross", lot, checked: report.checked };
        }
      }
    }
    if (report.orders.length !== (1 << doc.job.lot.length) - 1) throw Error("Missing grade orders.");
    report.complete = true;
    return report;
  }
  function onOrder(doc, lot, kind) {
    const job = { ...doc.job, lot };
    const control = CellTrial.check(doc.source, doc.mapping, { ...job, faults: [] });
    return template({ ...doc, job, control: control.trace }, kind);
  }
  function example(sketch, grid) {
    for (const item of [grid.at_recorded_start, grid.first])
      if (item?.edit === "wrong") return item.job.faults[0];
    for (const row of grid.rows) {
      const band = row.runs.find((run) => run[3] === "wrong");
      if (band) return fault(sketch, row.at, band[0]);
    }
    throw Error("This timing map has no wrong ID.");
  }
  globalThis.CellWindow = Object.freeze({
    example,
    cross,
    onOrder,
    bounds,
    compare,
    setup,
    probe,
    fault,
    find,
    reduce,
    template,
    order,
    both,
  });
})();
