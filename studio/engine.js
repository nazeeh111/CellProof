/* No host functions, network, real-time scheduler or output device. */
(() => {
  "use strict";
  const data = globalThis.CellData;
  const binary = Uint8Array.from(atob(data.image), (c) => c.charCodeAt(0));
  const module = new WebAssembly.Module(binary);
  if (WebAssembly.Module.imports(module).length) throw new Error("Expected isolated module");
  const native = new WebAssembly.Instance(module, {}).exports;
  const keys = ["scan", "bus", "rx", "tx", "speed", "brake", "dwell", "cycle", "mismatch"];
  const params = (c) => [
    ...keys.map((k) => c[k]),
    c.lot.length,
    [...c.lot].reduce((word, q, i) => (q === "R" ? word | (1 << i) : word), 0),
    c.offset,
    1500 * c.lot.length + 450,
    ...c.faults.flatMap((f) => [data.kinds.indexOf(f.kind), f.at, f.span]),
  ];

  // Only read the fourteen words visible to the function block, and stop
  // before the first tick at which the recorded disturbance could act.
  function learn(trace, policy) {
    if (!["clock", "ticket", "milestone"].includes(policy) || trace.case.faults.length !== 1)
      throw new RangeError("Choose exactly one disturbance and a supported timing rule");
    const { kind, at, span } = trace.case.faults[0];
    const rule = { kind, span, milestone: "clock", ticket: 0, delay: at };
    if (policy === "clock") return rule;
    const seen = new Set();
    for (const r of trace.rows) {
      if (r[0] >= at) break;
      if (!r[10] || !r[11]) continue;
      const ids = [
        r[22],
        r[14] && r[22],
        r[13] && r[22],
        r[13] && !r[14] && r[22],
        r[13] && r[15] && r[22],
        r[20] && r[22],
        r[23],
      ];
      for (let i = 0; i < (policy === "ticket" ? 1 : 7); i++) {
        const ticket = ids[i],
          key = i * 8 + ticket;
        if (ticket && !seen.has(key)) {
          seen.add(key);
          Object.assign(rule, { ticket, milestone: data.milestones[i + 1], delay: at - r[0] });
        }
      }
    }
    return rule;
  }

  // Cheap first-alert screen over the scratch buffer. Copy rows only when
  // users open a replay. Native acceptance always uses the separate checker.
  function screen(rows, events, lot) {
    let code = null,
      when = Infinity;
    for (let j = 0; j < events.length; j += 4) {
      const id = events[j + 1];
      if (id >= 6 && id <= 9) {
        when = events[j];
        code = ["empty", "coast", "uninspected", "route"][id - 6];
        break;
      }
    }
    for (let j = 0; j < rows.length && rows[j] < when; j += 33) {
      if (rows[j + 29] > rows[j + 7] || rows[j + 30] > rows[j + 8]) return "overcount";
      if ((!rows[j + 10] || !rows[j + 11]) && (rows[j + 24] || rows[j + 25] || rows[j + 26]))
        return "inhibit";
    }
    if (code) return code;
    const l = rows.length - 33;
    if (rows[l + 6] !== lot.length || rows[l + 2]) return "stall";
    const good = lot.split("G").length - 1;
    return rows[l + 29] === good && rows[l + 30] === lot.length - good ? null : "tally";
  }

  // Local preview of the pinned obligations. Use the independent native
  // checker to qualify a download. There is no editable threshold in the UI.
  const reviews = new WeakMap();
  function audit(rows, events, job) {
    const limits = data.contract,
      n = job.lot.length,
      end = n * 1500 + 450;
    const bad = new Map(),
      drops = [],
      expected = [0];
    let home = null,
      last = -1,
      order = 0;
    const fail = (name, t) => {
      if (!bad.has(name)) bad.set(name, t);
    };
    for (const letter of job.lot) expected.push(expected.at(-1) + Number(letter === "R"));
    for (let j = 0; j < events.length; j += 4) {
      const t = events[j],
        code = events[j + 1],
        id = events[j + 2],
        value = events[j + 3];
      if (t < last || t > end) fail("A07", t);
      last = t;
      if (code < 6) {
        if (code !== order % 6 || id !== Math.floor(order / 6) + 1) fail("A01", end);
        order++;
      }
      if ([0, 2, 3, 4].includes(code) && (id < 1 || id > n || value !== Number(job.lot[id - 1] === "R")))
        fail("A02", t);
      if (code === 4) drops.push(t);
      if (code === 5) home = t;
      if (code >= 6 && code <= 9) fail("A02", t);
    }
    if (order !== 6 * n) fail("A01", end);
    if (rows.length !== 33 * (1 + Math.floor(end / job.scan))) fail("A07", 0);
    let physical = 0,
      seen = 0,
      credited = 0,
      previous = -1;
    for (let j = 0; j < rows.length; j += 33) {
      const t = rows[j],
        age = rows[j + 1],
        sample = age < 0 ? -1 : t - age;
      if (t !== (j / 33) * job.scan || sample < previous || sample > t) fail("A07", t);
      previous = sample;
      const fresh = age >= 0 && age <= limits.oldest_valid_sample_ms;
      let permit = true;
      for (const f of job.faults)
        if (
          f.at <= t &&
          t < f.at + f.span &&
          (f.kind === "pause" || (f.kind === "bounce" && Math.floor(t / 17) % 3 !== 0))
        )
          permit = false;
      if (rows[j + 10] !== Number(permit) || rows[j + 11] !== Number(fresh)) fail("A07", t);
      while (physical < drops.length && drops[physical] < t) physical++;
      while (seen < drops.length && drops[seen] < sample) seen++;
      if (
        physical > n ||
        seen > n ||
        rows[j + 6] !== physical ||
        rows[j + 23] !== seen ||
        rows[j + 8] !== expected[physical] ||
        rows[j + 7] !== physical - expected[physical] ||
        rows[j + 21] !== Number(seen > 0 && job.lot[seen - 1] === "R")
      )
        fail("A07", t);
      if (fresh && permit) credited = seen;
      else if (rows[j + 24] || rows[j + 25] || rows[j + 26]) fail("A03", t);
      if (
        rows[j + 29] !== credited - expected[credited] ||
        rows[j + 30] !== expected[credited] ||
        rows[j + 31] !== credited
      )
        fail("A04", t);
      if (
        rows[j + 26] &&
        !(
          rows[j + 12] &&
          rows[j + 13] &&
          !rows[j + 14] &&
          rows[j + 15] &&
          rows[j + 27] === rows[j + 16] &&
          rows[j + 19] &&
          !rows[j + 20] &&
          rows[j + 28] === rows[j + 22] &&
          rows[j + 28] >= 1 &&
          rows[j + 28] <= n &&
          rows[j + 25] &&
          !rows[j + 24]
        )
      )
        fail("A06", t);
      if (rows[j + 3] < 0 || rows[j + 3] > limits.station_um) fail("A07", t);
    }
    let edge = 0,
      total = 0;
    for (const f of [...job.faults].sort((a, b) => a.at - b.at)) {
      total += Math.max(0, f.at + f.span - Math.max(f.at, edge));
      edge = Math.max(edge, f.at + f.span);
    }
    const cutoff = Math.min(
      end - 1,
      limits.useful_ms_per_piece * n +
        limits.startup_allowance_ms +
        Math.min(total, limits.outage_credit_max_ms),
    );
    const i = rows.length - 33;
    if (
      i < 0 ||
      !home ||
      home > cutoff ||
      rows[i + 2] ||
      rows[i + 24] ||
      rows[i + 26] ||
      rows[i + 32] !== 5 ||
      rows[i + 29] !== n - expected[n] ||
      rows[i + 30] !== expected[n] ||
      rows[i + 31] !== n ||
      drops.length !== n
    )
      fail("A05", end);
    const failures = Array.from(bad.keys()).sort();
    const first =
      failures.map((code) => ({ code, ms: bad.get(code) })).sort((a, b) => a.ms - b.ms)[0] || null;
    return {
      failures: failures.join(","),
      first,
      home: drops.length === n ? home : null,
      limit: cutoff,
    };
  }

  function execute(
    program,
    c,
    rule,
    full,
    ledger = false,
    camera = null,
    restart = null,
    custom = null,
  ) {
    if (
      !Number.isInteger(program) ||
      program < 0 ||
      program > 65535 ||
      (!camera && !restart && program >= data.gallerySize) ||
      typeof c.lot !== "string" ||
      !/^[GR]{1,6}$/.test(c.lot) ||
      !Array.isArray(c.faults) ||
      c.faults.length > (rule ? 7 : 8)
    )
      throw new RangeError("Invalid job parameters");
    const words = params(c);
    const fields = rule
      ? [
          data.milestones.indexOf(rule.milestone),
          rule.ticket,
          rule.delay,
          data.kinds.indexOf(rule.kind),
          rule.span,
        ]
      : [];
    if (camera) fields.push(camera.at, camera.width);
    if ([...words, ...fields].some((v) => !Number.isInteger(v) || v < 0 || v > 10000))
      throw new RangeError("Invalid job or trigger parameters");
    new Int32Array(native.memory.buffer, native.args(), 37).set(words);
    const count = custom
      ? runCustom(custom, c.faults.length)
      : restart
        ? native.reboot(program, c.faults.length, restart.policy, restart.cut)
        : camera
          ? native.camera(program, c.faults.length, ...fields)
          : rule
            ? native.react(program, c.faults.length, ...fields)
            : native.replay(program, c.faults.length);
    if (count < 1) throw new RangeError("Scenario outside the simulation limits (" + count + ")");
    const rows = new Int32Array(native.memory.buffer, native.rows(), count * 33);
    const events = new Int32Array(native.memory.buffer, native.events(), native.event_count() * 4);
    const nullable = (n) => (n < 0 ? null : n);
    const observed = rule ? nullable(native.hit_time()) : null;
    const onset = rule ? nullable(native.fire_time()) : null;
    const result = { observed, onset, code: screen(rows, events, c.lot) };
    const actual =
      rule && onset !== null
        ? { ...c, faults: [...c.faults, { kind: rule.kind, at: onset, span: rule.span }] }
        : c;
    result.audit = audit(rows, events, actual);
    // Receipt discovery only needs full rows when A04 could qualify.
    // Keep a copy of the power history for between-scan pauses.
    if (full === "receipt" && !result.audit.failures.includes("A04"))
      return { audit: result.audit, flat: rows.slice() };
    if (full === "flat") return { audit: result.audit, flat: rows.slice(), events: events.slice() };
    if (custom && !full) {
      // A final-receipt challenge needs just two times from the healthy
      // original. Avoid allocating hundreds of full arrays of scan rows.
      result.deposit = null;
      result.observed = null;
      for (let j = 0; j < events.length; j += 4)
        if (events[j + 1] === 4 && events[j + 2] === c.lot.length) result.deposit = events[j];
      for (let j = 0; j < rows.length; j += 33) {
        if (rows[j + 10] && rows[j + 11] && rows[j + 23] === c.lot.length) {
          result.observed = rows[j];
          break;
        }
      }
    }
    if (restart) {
      result.markers = Array.from(new Int32Array(native.memory.buffer, native.restart_words(), count));
      if (!restart.cut)
        result.masks = Array.from(new Int32Array(native.memory.buffer, native.restart_masks(), count));
    }
    if (ledger) {
      const observation = new Int32Array(count * 14 + events.length);
      for (let j = 0; j < count; j++) observation.set(rows.subarray(33 * j + 10, 33 * j + 24), 14 * j);
      observation.set(events, 14 * count);
      result.history = observation;
    }
    if (!full) return result;
    function copy(a, width) {
      return Array.from({ length: a.length / width }, (_, i) =>
        Array.from(a.subarray(i * width, i * width + width)),
      );
    }
    const log = copy(events, 4);
    for (const e of log) e[1] = data.events[e[1]];
    result.trace = { case: actual, fields: data.fields, rows: copy(rows, 33), events: log };
    reviews.set(result.trace, result.audit);
    return result;
  }
  // This is a planned trajectory check for all requested tickets. It is kept
  // outside the seven original functional requirements and the search score.
  function pathLimits(job) {
    const durations = Array.from(
      job.lot,
      (_, i) => job.cycle + (job.mismatch ? 23 * (1 + ((i + 1) % 3)) : 0),
    );
    const quickest = Math.min(...durations);
    const minimum = Math.max(...Object.values(data.axes).map((axis) => axis.min_ms));
    return {
      minimum: minimum - quickest + job.cycle,
      over: quickest < minimum,
      tickets: durations.flatMap((d, i) => (d < minimum ? [i + 1] : [])),
      y: data.axes.y_travel.peak_mm / quickest,
      z: data.axes.z_extension.peak_mm / quickest,
    };
  }
  // Offline test placement. Re-run the original before choosing the next
  // interruption. The editor and verifier both receive the fixed schedule.
  function interrupted(program, window, mismatch) {
    if (!["carry", "receipt"].includes(window)) throw new RangeError("Unknown pause window");
    let job = {
      ...data.defaults,
      lot: "GRGRGR",
      mismatch,
      faults: [
        { kind: "wedge", at: 100, span: 85 },
        { kind: "reorder", at: 350, span: 105 },
      ],
    };
    for (let id = 1; id <= job.lot.length; id++) {
      const trace = execute(program, job, null, true).trace;
      const scan = trace.rows.find(
        (r) =>
          r[11] && (window === "receipt" ? r[23] === id : r[20] && r[22] === id && r[23] === id - 1),
      );
      if (!scan) throw new Error("The next workpiece was not reached");
      job = { ...job, faults: [...job.faults, { kind: "pause", at: scan[0], span: 1 }] };
    }
    return job;
  }
  function reboot(name, c, when) {
    const policy = data.restart.policies.findIndex((v) => v.name === name);
    if (
      policy < 0 ||
      (when !== "every" &&
        when !== "probes" &&
        (!Number.isInteger(when) || when <= 0 || when % c.scan || when > c.lot.length * 1500 + 450))
    )
      throw new RangeError("Invalid restart");
    const cut = when === "every" ? -1 : when === "probes" ? 0 : when / c.scan;
    return execute(data.restart.policies[policy].program, c, null, true, false, null, { policy, cut });
  }
  // The same C simulation and event order are used for the library and
  // the customer block. Each invocation owns freshly initialized globals.
  function runCustom(module, n) {
    const table = native.__indirect_function_table;
    const slot = native.adapter_slot(),
      prior = table.get(slot);
    const plc = new WebAssembly.Instance(module, { cell: { memory: native.memory } });
    try {
      table.set(slot, plc.exports.scan);
      const result = native.custom_run(n, slot);
      if (result === -3) throw Error("The controller exceeded the loop budget on one scan.");
      return result;
    } finally {
      table.set(slot, prior);
    }
  }
  function scanTape(module, inputs) {
    const plc = new WebAssembly.Instance(module, { cell: { memory: native.memory } });
    const base = native.args();
    const io = new Int32Array(native.memory.buffer, base, 23);
    return inputs.map((x) => {
      if (x.length !== 14 || !x.every(Number.isInteger)) throw Error("Incomplete input tape.");
      io.set(x);
      if (plc.exports.scan(0, base, base + 56) !== 0) throw Error("Scan exceeded the loop budget.");
      return Array.from(io.subarray(14, 23));
    });
  }
  // The crossed panel needs only the verdict and effective servo history.
  // Keep the scratch rows flat. Execute the candidate once more on a
  // fresh instance with the original fourteen-word input image at each scan.
  function pair(original, edit, job) {
    const load = (program) => {
      const result = execute(0, job, null, "flat", false, null, null, program);
      return { audit: result.audit, trace: { case: job, flat: result.flat }, events: result.events };
    };
    const a = load(original),
      b = load(edit);
    const old = a.trace.flat,
      current = b.trace.flat;
    let same =
      old.length === current.length &&
      a.events.length === b.events.length &&
      a.events.every((v, i) => v === b.events[i]);
    if (same) {
      const instance = new WebAssembly.Instance(edit, { cell: { memory: native.memory } });
      const base = native.args(),
        io = new Int32Array(native.memory.buffer, base, 23);
      scans: for (let i = 0; i < old.length; i += 33) {
        for (let j = 0; j < 29; j++)
          if (old[i + j] !== current[i + j]) {
            same = false;
            break scans;
          }
        if (old[i + 32] !== current[i + 32]) {
          same = false;
          break;
        }
        for (let j = 0; j < 14; j++) io[j] = old[i + 10 + j];
        if (instance.exports.scan(0, base, base + 56) !== 0)
          throw Error("Scan exceeded the loop budget.");
        for (let j = 0; j < 9; j++)
          if (io[14 + j] !== current[i + 24 + j]) {
            same = false;
            break scans;
          }
      }
    }
    return { a, b, result: same && !b.audit.failures };
  }
  globalThis.CellSim = {
    pair,
    custom: (module, job, full = true) => execute(0, job, null, full, false, null, null, module),
    scanTape,
    reboot,
    interrupted,
    pathLimits,
    replay: (program, c) => execute(program, c, null, true).trace,
    observe: (program, c, rule) => execute(program, c, rule, true),
    probe: (program, c, rule = null, ledger = false) => execute(program, c, rule, false, ledger),
    camera: (program, c, at, width) => execute(program, c, null, true, false, { at, width }).trace,
    review: (trace) => reviews.get(trace),
    learn,
  };
})();
