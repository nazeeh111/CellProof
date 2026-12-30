/* Explore a serial sorter's first scan, without using names as evidence.
 * Every trial starts at the declared initial values. This is a separate
 * experiment on artificial input images, never a run on equipment. */
(() => {
  "use strict";
  const { roles, canBind, empty, connect, bind } = CellAdapter;
  const role = Object.fromEntries(roles.map((r) => [r.key, r]));
  const bits = (m) => {
    const result = [];
    for (; m; m &= m - 1) result.push(m & -m);
    return result;
  };
  const position = (b) => 31 - Math.clz32(b);
  const ensure = (ok, message) => {
    if (!ok) throw Error(message);
  };
  // A conjunction picks a face of a Boolean cube. The intersection of
  // all its true rows gives the required literals. Check the cardinality
  // as well, so a hole (even a single one) cannot be mistaken for a match.
  function face(values, asserted) {
    let must = values.length - 1,
      may = 0,
      count = 0;
    for (let i = 0; i < values.length; ++i) {
      if (!asserted(values[i])) continue;
      must &= i;
      may |= i;
      count++;
    }
    if (!count || count !== 2 ** bits(may ^ must).length) return null;
    return { mask: must | ((values.length - 1) ^ may), on: must };
  }
  const withBit = (base, bit, positive) => ({
    mask: base.mask | bit,
    on: base.on | (positive ? bit : 0),
  });
  function extendsBy(c, base, n) {
    return (
      (c.mask & base.mask) === base.mask &&
      (c.on & base.mask) === base.on &&
      bits(c.mask ^ base.mask).length === n
    );
  }
  async function observe(block, period, tick, emptyScans) {
    const bools = block.ports.filter((v) => canBind(v, role.permit));
    const words = block.ports.filter((v) => canBind(v, role.part));
    const inputs = bools.concat(words);
    const outputs = block.ports.filter(
      (v) => v.written && (canBind(v, role.pick) || canBind(v, role.phase)),
    );
    ensure(
      bools.length >= 12 &&
        bools.length <= 14 &&
        words.length === 2 &&
        !block.ports.some((v) => v.scope === "VAR_INPUT" && !inputs.includes(v)),
      "This probe needs 12 to 14 Boolean inputs and two integer IDs. Use the manual map for other interfaces.",
    );
    ensure(
      outputs.length <= 64 && block.vars.length <= 160,
      "Too many fields for the first-scan probe. Use the manual map.",
    );
    const total = 1 << inputs.length,
      first = 1 << bools.length,
      second = first << 1;
    const layout = (list) => list.map((v, role) => ({ v, role }));
    const module = CellST.compile(
      block,
      { inputs: layout(inputs), outputs: layout(outputs) },
      period,
      block.vars,
    );
    const memory = new WebAssembly.Memory({ initial: 1 });
    const raw = new Int32Array(memory.buffer);
    const { exports } = new WebAssembly.Instance(module, { cell: { memory } });
    const reset = block.vars.map((v, i) => [exports["local" + i], v.initial]);
    const columns = outputs.map(() => new Int32Array(total));
    const ids = words.map(() => new Int32Array(total));
    const stride = Math.floor(1024 / (emptyScans + 1));
    for (let i = 0; i < total; ++i) {
      if (i % stride === 0) await tick(i, total);
      // Reset all globals, including private flags, the clock and FB internals.
      for (let j = 0; j < reset.length; ++j) reset[j][0].value = reset[j][1];
      for (let j = 0; j < bools.length; ++j) raw[j] = (i >>> j) & 1;
      // Optional synthetic prelude. Keep this pattern of raw contacts,
      // present no part and no receipt, then measure exactly one scan.
      // An ordinary job always starts from the unaltered initial state.
      if (emptyScans) {
        raw[bools.length] = raw[bools.length + 1] = 0;
        for (let step = 0; step < emptyScans; step++)
          ensure(exports.scan(0, 0, 256) === 0, "The startup probe exceeded its execution budget.");
      }
      raw[bools.length] = ids[0][i] = i & first ? (i & second ? 4 : 2) : 0;
      raw[bools.length + 1] = ids[1][i] = i & second ? (i & first ? 6 : 3) : 0;
      ensure(exports.scan(0, 0, 256) === 0, "A synthetic scan exceeded its execution budget.");
      for (let j = 0; j < outputs.length; ++j) columns[j][i] = raw[64 + j];
    }
    await tick(total, total);
    const switches = [],
      counts = [],
      copies = [],
      idle = [];
    const add = (list, pattern, v, invert = false, id = 0) => {
      if (pattern) list.push({ ...pattern, v, invert, id });
    };
    for (const [k, v] of outputs.entries()) {
      const values = columns[k];
      if (v.type === "BOOL") {
        add(switches, face(values, Boolean), v);
        add(
          switches,
          face(values, (x) => !x),
          v,
          true,
        );
        continue;
      }
      add(
        idle,
        face(values, (x) => x === 5),
        v,
      );
      const raised = face(values, Boolean);
      if (!raised) continue;
      if (values.every((x) => x === 0 || x === 1)) add(counts, raised, v);
      for (const [i, bit] of [first, second].entries()) {
        if (
          raised.on & bit &&
          !(raised.mask & (bit === first ? second : first)) &&
          values.every((x, j) => !x || x === ids[i][j])
        )
          add(copies, raised, v, false, bit);
      }
    }
    return {
      inputs,
      switches,
      counts,
      copies,
      idle: idle.concat(switches),
      total,
      booleanMask: first - 1,
    };
  }
  // Match relations between responses before enumerating permutations.
  // For example both counters extend the same credit condition by one
  // contact, with opposite polarity. Neither contact orientation is preferred.
  function solve(block, table) {
    const { inputs, switches, counts, copies, idle, booleanMask } = table;
    const maps = [],
      found = new Set();
    let steps = 0;
    function charge() {
      ensure(
        ++steps <= 250000 && maps.length <= 2048,
        "Too many indistinguishable bindings. No partial result was used. Map the known terminals manually.",
      );
    }
    function* more(list, base, extra) {
      for (const c of list) {
        charge();
        if (extendsBy(c, base, extra)) yield c;
      }
    }
    function input(bit, sample, normal = true) {
      return { v: inputs[position(bit)], invert: !!(sample.on & bit) !== normal };
    }
    function assign(pins) {
      charge();
      const assigned = Object.values(pins).map((p) => p.v.key);
      const used = new Set(assigned);
      if (used.size !== roles.length) return;
      const free = inputs.filter((v) => !used.has(v.key));
      const map = empty(block);
      for (const r of roles) {
        const { v, invert } = pins[r.key];
        connect(map, r, v, invert);
      }
      // Sweep both settings of every extra input. A required enable
      // must be asserted. Unobserved settings remain explicit choices.
      for (let i = 0; i < 1 << free.length; i++) {
        charge();
        const constants = Object.create(null);
        let ok = true;
        for (const [j, v] of free.entries()) {
          const bit = 1 << inputs.indexOf(v);
          constants[v.raw] = (i >>> j) & 1;
          if (pins.booked.mask & bit && !!constants[v.raw] !== !!(pins.booked.on & bit)) ok = false;
        }
        if (!ok) continue;
        const entry = { ...map, constants };
        const key = JSON.stringify(entry);
        if (found.has(key)) continue;
        bind(block, entry);
        maps.push(entry);
        found.add(key);
      }
    }
    // Fields are grouped by the increment condition before choosing a
    // tray label. An optional extra inhibit can exchange roles with either
    // enable. The leftover inhibit must be held at its enabling value.
    function* accounting() {
      for (const booked of copies) {
        const gate = { mask: booked.mask ^ booked.id, on: booked.on ^ booked.id };
        const enables = bits(gate.mask);
        if (enables.length < 2 || enables.length > bits(booleanMask).length - 10) continue;
        for (const good of more(counts, booked, 1)) {
          const bin = good.mask ^ booked.mask;
          if (!(bin & booleanMask)) continue;
          const opposite = { mask: good.mask, on: good.on ^ bin };
          for (const scrap of more(counts, opposite, 0)) {
            const pins = {
              booked,
              good,
              scrap,
              receipt: input(booked.id, booked),
              receipt_reject: input(bin, scrap),
            };
            yield { pins, gate, enables };
          }
        }
      }
    }
    // With a part, the robot must be free and enabled. A grip has four
    // extra requirements. Idle uses the same free contact without a part.
    function* motion({ gate, pins }) {
      for (const ticket of copies) {
        if (ticket.id === pins.booked.id) continue;
        const waiting = withBit(gate, ticket.id, false),
          present = withBit(gate, ticket.id, true);
        for (const phase of more(idle, waiting, 1)) {
          const clear = phase.mask ^ waiting.mask;
          if (!(clear & booleanMask)) continue;
          const free = withBit(present, clear, phase.on & clear);
          if (!extendsBy(ticket, free, 5)) continue;
          for (const servo of more(switches, gate, 1)) {
            const ready = servo.mask ^ gate.mask;
            if (!(ready & booleanMask) || !extendsBy(ticket, servo, 6)) continue;
            const conditions = ticket.mask ^ (free.mask | ready);
            if (bits(conditions).length !== 4) continue;
            for (const pick of more(switches, ticket, 0)) {
              const outputs = {
                phase,
                servo,
                pick,
                ticket,
                part: input(ticket.id, ticket),
                busy: input(clear, phase, false),
                arm_ok: input(ready, servo),
              };
              yield { outputs, free, conditions };
            }
          }
        }
      }
    }
    // The belt and grip conditions share one opposite literal (seated).
    // Preserve the two motor permutations and all six sensor permutations.
    function* routing({ outputs, free, conditions }) {
      const { pick } = outputs;
      for (const divert of more(switches, pick, 1)) {
        const sort = divert.mask ^ pick.mask;
        for (const conveyor of more(switches, free, 3)) {
          const motor = conveyor.mask ^ free.mask,
            seat = conditions & motor;
          if (bits(seat).length !== 1 || !((pick.on ^ conveyor.on) & seat)) continue;
          if ((sort | motor | conditions) & ~booleanMask) continue;
          const sensor = conditions ^ seat,
            drive = motor ^ seat;
          const base = { divert, conveyor, seated: input(seat, pick), reject: input(sort, divert) };
          for (const ok of bits(drive)) {
            const motorPins = {
              drive_ok: input(ok, conveyor),
              jammed: input(drive ^ ok, conveyor, false),
            };
            for (const beam of bits(sensor))
              for (const image of bits(sensor ^ beam)) {
                yield {
                  ...base,
                  ...motorPins,
                  beam: input(beam, pick),
                  image: input(image, pick),
                  moving: input(sensor ^ beam ^ image, pick, false),
                };
              }
          }
        }
      }
    }
    for (const credit of accounting()) {
      const { pins, gate, enables } = credit;
      for (const move of motion(credit))
        for (const route of routing(move)) {
          for (const permit of enables)
            for (const valid of bits(gate.mask ^ permit)) {
              assign({
                ...pins,
                ...move.outputs,
                ...route,
                permit: input(permit, gate),
                valid: input(valid, gate),
              });
            }
        }
    }
    charge();
    if (!maps.length) {
      const error = Error(
        "No exact first-scan match. This shortcut expects immediate sorting and credit. Keep the manual bindings or check startup.",
      );
      error.unmatched = true;
      throw error;
    }
    return maps;
  }
  async function infer(block, period = 10, tick = () => {}, emptyScans = 0) {
    ensure(
      Number.isInteger(emptyScans) && emptyScans >= 0 && emptyScans <= 8,
      "Choose zero to eight empty startup scans.",
    );
    const table = await observe(block, period, tick, emptyScans);
    try {
      return { scans: table.total, emptyScans, maps: solve(block, table) };
    } catch (error) {
      if (error.unmatched && emptyScans)
        error.message =
          "No exact match after " +
          emptyScans +
          " empty startup scans. Other startup histories are untested.";
      throw error;
    }
  }
  // Use only as an explicit answer from the engineer. A program can
  // legitimately publish counts or its credited ID through a local.
  function commandPins(block, maps) {
    const outputs = new Set(block.ports.filter((v) => v.scope === "VAR_OUTPUT").map((v) => v.key));
    return maps.filter((m) =>
      ["conveyor", "servo", "pick", "divert", "ticket"].every((k) =>
        outputs.has(m.signals[k].name.toUpperCase()),
      ),
    );
  }
  // Never resolve a symmetry by source order, spelling, or which credit
  // happens to pass. Present the correlated alternatives as one choice.
  const equal = (a, b) =>
    a?.name?.toUpperCase() === b?.name?.toUpperCase() && a?.type === b?.type && a?.invert === b?.invert;
  const describe = (p) => p.name + (p.invert ? " · inverted" : "");
  function retain(maps, current, omitCredit = false) {
    return maps.filter(
      (m) =>
        Object.entries(current.signals).every(
          ([k, v]) => (omitCredit && k === "booked") || equal(m.signals[k], v),
        ) &&
        Object.entries(current.constants).every(([k, v]) =>
          Object.keys(m.constants).some(
            (x) => x.toUpperCase() === k.toUpperCase() && m.constants[x] === v,
          ),
        ),
    );
  }
  function summary(maps) {
    ensure(maps.length, "No matching map.");
    const fixed = {},
      uncertain = {};
    for (const r of roles) {
      const choices = new Map(maps.map((m) => [describe(m.signals[r.key]), m.signals[r.key]]));
      if (choices.size === 1) fixed[r.key] = maps[0].signals[r.key];
      else uncertain[r.key] = [...choices.values()];
    }
    return { total: maps.length, fixed, uncertain };
  }
  const priorities = ["good", "permit", "valid", "drive_ok", "beam", "image"];
  function question(maps, preferred = null) {
    ensure(maps.length, "No matching map.");
    if (maps.length === 1) return null;
    const split = (key, label, choice) => {
      const groups = new Map();
      for (const m of maps) {
        const text = choice(m);
        if (!groups.has(text)) groups.set(text, []);
        groups.get(text).push(m);
      }
      if (groups.size < 2) return null;
      const options = Array.from(groups, ([text, maps]) => ({ text, maps }));
      return { key, label, options };
    };
    for (const key of new Set([
      ...(preferred && Object.hasOwn(role, preferred) ? [preferred] : []),
      ...priorities,
      ...roles.map((r) => r.key),
    ])) {
      if (key === "booked") continue;
      const q = split(key, role[key].label, (m) => describe(m.signals[key]));
      if (q) return q;
    }
    for (const name of Object.keys(maps[0].constants)) {
      const q = split("constant", name, (m) => name + " = " + m.constants[name]);
      if (q) return q;
    }
    return split("booked", role.booked.label, (m) => describe(m.signals.booked));
  }

  // Count single-role questions on every default branch. A bulk import of
  // known assignments is optional and is excluded from these counts.
  function prompts(maps) {
    const histogram = {};
    function visit(rows, n) {
      const q = question(rows);
      if (!q) {
        ensure(rows.length === 1, "Ambiguous bindings could not be separated.");
        histogram[n] = (histogram[n] ?? 0) + 1;
      } else for (const c of q.options) visit(c.maps, n + 1);
    }
    visit(maps, 0);
    return histogram;
  }
  function control(block, map, settings) {
    const plc = CellAdapter.setup(block.source, map);
    const jobs = [
      { ...settings, faults: [] },
      { ...settings, lot: "RGGR", mismatch: 1 - (+settings.mismatch || 0), faults: [] },
    ];
    return jobs.map((job) => ({ job, passed: CellTrial.evaluate(plc, job).pass }));
  }
  // A correct private cursor and an incorrect display may be identical on
  // every startup probe. Compare all remaining readings on one input tape.
  // The other eight outputs must reproduce exactly on every scan.
  async function distinguish(block, maps, settings, tick = () => {}, kind = "either") {
    ensure(question(maps)?.key === "booked", "First resolve all roles except the credited ticket.");
    ensure(maps.length <= 12, "More than twelve possible readings. Check the observed field manually.");
    const programs = maps.map((map) => CellAdapter.setup(block.source, map));
    const normal = { ...settings, faults: [] };
    const healthy = CellTrial.evaluate(programs[0], normal);
    let runs = 0;
    async function compare(result) {
      await tick(++runs);
      const { trace, ledger } = result;
      const tapes = programs.map((p) => p.tape(trace.case, trace.rows));
      for (const [j, tape] of tapes.entries())
        for (const [i, out] of tape.entries())
          ensure(
            out.every((v, k) => (j !== 0 && k === 7) || v === trace.rows[i][24 + k]),
            "Replay changed an unrelated output. Check the bindings manually.",
          );
      for (const c of ledger.claims) {
        if (!c.correct_bin_increment) continue;
        const fields = tapes.map((rows, i) => ({
          name: maps[i].signals.booked.name,
          before: rows[c.scan - 1]?.[7] ?? null,
          value: rows[c.scan][7],
          after: rows[c.scan + 1]?.[7] ?? null,
        }));
        if (fields.some((f) => f.value !== fields[0].value))
          return {
            job: trace.case,
            at: c.at,
            deposit: c.deposit,
            ticket: c.ticket,
            bin: c.bin,
            fields,
            runs,
          };
      }
      return null;
    }
    const before = await compare(healthy);
    if (before) return before;
    for (const c of healthy.ledger.claims.filter((x) => x.ticket > 1)) {
      const tests = [
        { kind: "pause", at: c.at, span: 1 },
        { kind: "pause", at: c.at, span: normal.scan + 1 },
        { kind: "link", at: c.deposit + 1, span: 45 + normal.scan * 2 + normal.bus },
      ];
      for (const fault of tests) {
        if (kind !== "either" && kind !== fault.kind) continue;
        const witness = await compare(CellTrial.evaluate(programs[0], { ...normal, faults: [fault] }));
        if (witness) return witness;
      }
    }
    return { runs, fields: [] };
  }
  globalThis.CellInference = Object.freeze({
    infer,
    retain,
    summary,
    prompts,
    commandPins,
    question,
    control,
    distinguish,
    describe,
  });
})();
