/* Receipt-identity search and replay. The controller is never given the
 * physical event log, the reference order or any result of the audit. */
(() => {
  "use strict";
  const require = (v, msg) => {
    if (!v) throw Error(msg);
  };
  const equal = (a, b) => JSON.stringify(a) === JSON.stringify(b);
  function stable(v) {
    if (Array.isArray(v)) return v.map(stable);
    if (v && typeof v === "object")
      return Object.fromEntries(
        Object.keys(v)
          .sort()
          .map((k) => [k, stable(v[k])]),
      );
    return v;
  }
  const same = (a, b) => equal(stable(a), stable(b));
  const ticketFormat = "cellproof.ticket.v1";
  function inspect(trace) {
    const drops = trace.events.filter((e) => e[1] === "deposit");
    const earned = [0, 0],
      mismatches = [],
      claims = [];
    let cursor = 0,
      visible = 0,
      prev = [0, 0, 0];
    for (let i = 0; i < trace.rows.length; i++) {
      const r = trace.rows[i],
        sample = r[1] < 0 ? -1 : r[0] - r[1];
      while (visible < drops.length && drops[visible][0] < sample) visible++;
      require(r[23] === visible, "Receipt register and release history disagree.");
      const due = r[10] && r[11] ? visible : cursor;
      const booking = r.slice(29, 32),
        next = due > cursor;
      if (next) {
        require(due === cursor + 1, "More than one unbooked workpiece.");
        const e = drops[cursor++];
        require(e[2] === due, "Unexpected physical ticket sequence.");
        earned[e[3]]++;
        const cleanDelta = booking[0] - prev[0] === 1 - e[3] && booking[1] - prev[1] === e[3];
        const credited = booking[2];
        const claim = {
          scan: i,
          at: r[0],
          sample,
          deposit: e[0],
          ticket: e[2],
          credited,
          bin: e[3] ? "R" : "G",
          correct_bin_increment: cleanDelta,
          counts: booking.slice(0, 2),
        };
        claims.push(claim);
      }
      if (booking[0] !== earned[0] || booking[1] !== earned[1] || booking[2] !== cursor)
        mismatches.push(i);
      prev = booking;
    }
    const last = trace.rows.at(-1);
    const expected = [...trace.case.lot].reduce(
      (a, v) => {
        a[+(v === "R")]++;
        return a;
      },
      [0, 0],
    );
    const final = last.slice(29, 31);
    const wrong =
      claims.find(
        (c) =>
          c.ticket !== c.credited &&
          c.credited > 0 &&
          c.credited <= trace.case.lot.length &&
          c.correct_bin_increment &&
          equal(c.counts, trace.rows[c.scan].slice(7, 9)),
      ) || null;
    return {
      expected,
      final,
      claims,
      wrong,
      mismatches,
      totals_match: equal(final, expected),
      physical: last.slice(7, 9),
    };
  }
  function check(source, mapping, job) {
    const plc = CellAdapter.setup(source, mapping);
    return evaluate(plc, job);
  }
  function evaluate(plc, job) {
    const r = plc.run(job);
    const ledger = inspect(r.trace);
    return {
      trace: r.trace,
      audit: r.audit,
      ledger,
      pass: !r.audit.failures && !ledger.mismatches.length,
    };
  }
  function indexAt(t, id) {
    return t.rows.findIndex((r) => r[23] === id && r[11]);
  }
  function shift(control, disrupted, ticket) {
    const left = control.trace,
      right = disrupted.trace;
    const a = indexAt(left, ticket),
      b = indexAt(right, ticket);
    if (a < 0 || b < 0) return null;
    const before = left.events.find((e) => e[1] === "deposit" && e[2] === ticket);
    const after = right.events.find((e) => e[1] === "deposit" && e[2] === ticket);
    return {
      normal: left.rows[a][0],
      observed: right.rows[b][0],
      same_release: equal(before, after),
      delay_ms: right.rows[b][0] - left.rows[a][0],
    };
  }
  function hit(control, incident) {
    const job = incident.trace.case,
      fault = job.faults[0],
      c = incident.ledger.wrong;
    if (
      !control.pass ||
      !fault ||
      job.faults.length !== 1 ||
      !c ||
      incident.ledger.mismatches[0] !== c.scan ||
      !incident.ledger.totals_match ||
      !equal(incident.ledger.physical, incident.ledger.expected) ||
      !incident.audit.home ||
      incident.audit.home > incident.audit.limit ||
      !["A04", "A04,A05"].includes(incident.audit.failures)
    )
      return null;
    const lag = shift(control, incident, c.ticket);
    if (
      fault.kind === "link" &&
      (!lag || !lag.same_release || lag.delay_ms <= 0 || fault.at <= c.deposit)
    )
      return null;
    if (
      fault.kind === "pause" &&
      !(
        fault.at <= c.at &&
        incident.trace.rows.some((r) => r[0] >= fault.at && r[0] < fault.at + fault.span && !r[10])
      )
    )
      return null;
    return { kind: fault.kind, ticket: c.ticket, credited: c.credited, at: c.at, lag };
  }
  const plain = (job) => ({ ...job, faults: [] });
  function* perturbations(ref, kind) {
    const job = ref.trace.case,
      seen = new Set();
    const visits = ref.ledger.claims
      .filter((c) => c.ticket > 1)
      .concat(ref.ledger.claims.filter((c) => c.ticket === 1));
    for (const claim of visits) {
      const r = ref.trace.rows[indexAt(ref.trace, claim.ticket)];
      if (!r) continue;
      const sample = r[0] - r[1];
      const starts =
        kind === "pause"
          ? [r[0], r[0] - job.scan, r[0] + job.scan, claim.deposit + 1, r[0] - 1]
          : [sample, claim.deposit + 1, Math.max(claim.deposit + 1, sample - job.bus)];
      const durations =
        kind === "pause"
          ? [job.scan, 1, job.scan * 2 + 1, 65]
          : [1, job.bus + job.scan, 42 + job.scan + job.bus, 85];
      for (const at of starts)
        for (const span of durations) {
          const tag = at + "-" + span;
          if (at < 0 || at + span > ref.trace.rows.at(-1)[0] || seen.has(tag)) continue;
          seen.add(tag);
          yield { ...job, faults: [{ kind, at, span }] };
        }
    }
  }
  function neighbors(job) {
    const f = job.faults[0],
      out = [plain(job)];
    if (f.span > 1)
      for (const delta of [0, 1])
        out.push({ ...job, faults: [{ ...f, at: f.at + delta, span: f.span - 1 }] });
    if (job.lot.length > 1)
      for (let i = 0; i < job.lot.length; i++) {
        const lot = job.lot.slice(0, i) + job.lot.slice(i + 1);
        if (f.at + f.span <= 1500 * lot.length + 450) out.push({ ...job, lot });
      }
    return [...new Map(out.map((c) => [JSON.stringify(c), c])).values()];
  }
  const fingerprint = (h) => (h ? [h.kind, h.ticket, h.credited] : []);
  // Ticket numbers are local to an order. Deleting its first piece can
  // reuse the numbers for different grades. Freeze the complete prefix
  // through BOTH IDs when comparing reductions.
  function sameOrder(left, right, h) {
    const end = Math.max(h.ticket, h.credited);
    return left.lot.slice(0, end) === right.lot.slice(0, end);
  }
  async function search(plc, settings = {}, update = () => {}) {
    const job = plain({ ...CellData.defaults, lot: "GRGR", ...(settings.job || {}) });
    schema(job);
    const choice = settings.kind || "either";
    require(["either", "pause", "link"].includes(choice), "Choose a supported disturbance.");
    require(/^[GR]{2,6}$/.test(job.lot), "Enter two to six grades using G and R.");
    const controls = new Map();
    let simulations = 0,
      attempts = 0,
      shrunk = 0;
    const run = (c) => {
      simulations++;
      return evaluate(plc, c);
    };
    const baseline = (c) => {
      if (!controls.has(c.lot)) controls.set(c.lot, run(plain(c)));
      return controls.get(c.lot);
    };
    const calm = baseline(job);
    if (!calm.pass)
      throw Error(
        "The undisturbed job failed " +
          (calm.audit.failures || "the receipt ledger") +
          ". Check the map and source before attributing a timing fault.",
      );
    let target, first;
    const seed = settings.seed;
    if (seed !== undefined) {
      first = { ...job, faults: [seed] };
      schema(first);
      require(seed.kind === choice &&
        choice !== "either" &&
        Number.isInteger(seed.at) &&
        Number.isInteger(seed.span) &&
        seed.at >= 0 &&
        seed.span > 0 &&
        seed.span < Math.floor(((job.cycle + 69 * job.mismatch) * 3) / 10) &&
        seed.at + seed.span <= 1500 * job.lot.length + 450, "Invalid selected timing.");
      target = hit(calm, run(first));
      attempts++;
      require(target, "This timing has no wrong ID with matching final counts.");
    } else
      find: for (const mode of choice === "either" ? ["pause", "link"] : [choice]) {
        for (const variant of perturbations(calm, mode)) {
          const evidence = run(variant);
          attempts++;
          const found = hit(calm, evidence);
          if (found) {
            target = found;
            first = variant;
            break find;
          }
          if (attempts % 8 === 0) await update({ step: "search", simulations, attempts });
        }
      }
    if (!target)
      throw Error(
        "No wrong-ticket credit with matching final counts in " +
          attempts +
          " targeted trials. Other timings remain untested.",
      );
    const considered = new Set();
    function preserves(c) {
      if (!c.faults.length) return false;
      const id = JSON.stringify(c);
      if (considered.has(id)) return false;
      considered.add(id);
      const base = baseline(c);
      return (
        base.pass &&
        equal(fingerprint(hit(base, run(c))), fingerprint(target)) &&
        sameOrder(job, c, target)
      );
    }
    let small = first;
    // Greedy prefix and interval reduction followed by an explicit pass over
    // both one-ms edge trims, event deletion and every one-piece deletion.
    for (const stride of [64, 32, 16, 8, 4, 2, 1]) {
      let moved = true;
      while (moved) {
        moved = false;
        const f = small.faults[0];
        let variants = [];
        if (stride === 1) variants = neighbors(small);
        else if (f.span > stride)
          variants = [0, stride].map((shift) => ({
            ...small,
            faults: [{ ...f, at: f.at + shift, span: f.span - stride }],
          }));
        for (const next of variants) {
          if (preserves(next)) {
            small = next;
            moved = true;
            break;
          }
          if (simulations % 8 === 0) await update({ step: "reduce", simulations, attempts });
        }
      }
    }
    // For link loss, also compare every shorter integer interval that can
    // suppress the first healthy observation *after the same release*.
    // No later start can remove an already acquired sample. For a pause,
    // certify every proper nonempty subinterval of the retained pulse.
    let shorter = 0;
    {
      let changed = true;
      while (changed) {
        changed = false;
        shorter = 0;
        const reference = baseline(small),
          clean = reference.trace;
        const e = clean.events.find((e) => e[1] === "deposit" && e[2] === target.ticket);
        const row = clean.rows[indexAt(clean, target.ticket)];
        all: for (let w = 1; w < small.faults[0].span; w++) {
          const f = small.faults[0];
          const lo = f.kind === "link" ? e[0] + 1 : f.at;
          const hi = f.kind === "link" ? row[0] - row[1] : f.at + f.span - w;
          for (let at = lo; at <= hi; at++) {
            if (at + w > 1500 * small.lot.length + 450) continue;
            const proposal = { ...small, faults: [{ kind: f.kind, at, span: w }] };
            shorter++;
            if (preserves(proposal)) {
              small = proposal;
              changed = true;
              break all;
            }
            if (shorter % 12 === 0) await update({ step: "certify", simulations, attempts });
          }
        }
        if (changed) continue;
        for (const next of neighbors(small)) {
          if (preserves(next)) {
            small = next;
            changed = true;
            break;
          }
        }
      }
    }
    const base = baseline(small),
      incident = run(small);
    const signature = hit(base, incident);
    require(sameOrder(job, small, target) &&
      equal(fingerprint(signature), fingerprint(target)), "Reduction changed the credited ticket.");
    for (const c of neighbors(small)) {
      const b = baseline(c);
      const a = c.faults.length ? run(c) : b;
      shrunk++;
      require(!b.pass ||
        !sameOrder(job, c, target) ||
        !equal(fingerprint(hit(b, a)), fingerprint(target)), "Witness can still be reduced.");
    }
    return {
      format: ticketFormat,
      source: plc.block.source,
      mapping: plc.map,
      job: small,
      request: { job, kind: choice, ...(seed ? { seed } : {}) },
      initial: first,
      search: { simulations, attempts, neighbors: shrunk, shorter },
      signature,
      control: base.trace,
      original: incident.trace,
    };
  }
  // Place the *same duration* on a changed line. Only the clean original
  // controller supplies timing references. There is no search over the new
  // line, and a candidate cannot move its own test.
  function retime(doc, ref) {
    const f = doc.job.faults[0],
      target = doc.signature.ticket;
    const old = doc.control.rows[indexAt(doc.control, target)];
    const observed = ref.trace.rows[indexAt(ref.trace, target)];
    const release = ref.ledger.claims.find((c) => c.ticket === target)?.deposit;
    if (!old || !observed || release === undefined) return null;
    const at =
      f.kind === "pause"
        ? observed[0] + f.at - old[0]
        : Math.max(release + 1, observed[0] - observed[1] + f.at - (old[0] - old[1]));
    if (at < 0 || at + f.span > ref.trace.case.lot.length * 1500 + 450) return null;
    return { ...ref.trace.case, faults: [{ ...f, at }] };
  }
  function transfer(plc, doc) {
    const cells = [],
      cases = [];
    for (const mismatch of [0, 1])
      for (const scan of [7, 13])
        for (const offset of [0, 1, 4]) {
          const job = {
            ...CellData.defaults,
            lot: doc.job.lot,
            scan,
            bus: scan === 7 ? 5 : 11,
            rx: scan === 7 ? 2 : 7,
            tx: 4,
            mismatch,
            offset,
          };
          const ref = evaluate(plc, job),
            fixed = { ...job, faults: doc.job.faults },
            aligned = retime(doc, ref);
          const target = fingerprint(doc.signature);
          function score(c) {
            if (!c || !ref.pass) return null;
            const h = hit(ref, evaluate(plc, c));
            return equal(fingerprint(h), target);
          }
          cases.push(job, fixed);
          if (aligned) cases.push(aligned);
          // A separate, variable-width ablation. No post-release frame may
          // arrive through the first scan strictly past the age limit. The
          // minimum latency is rx for both laws, including jitter.
          const drop = ref.ledger.claims.find((c) => c.ticket === doc.signature.ticket)?.deposit;
          let expired = null,
            span = null;
          if (doc.signature.kind === "link" && drop !== undefined) {
            const stale =
              (Math.floor((drop + CellData.contract.oldest_valid_sample_ms) / scan) + 1) * scan;
            const width = stale - job.rx - drop;
            if (drop + 1 + width <= job.lot.length * 1500 + 450) {
              span = width;
              const aging = { ...job, faults: [{ kind: "link", at: drop + 1, span }] };
              cases.push(aging);
              expired = score(aging);
            }
          }
          if (doc.signature.kind === "pause" && aligned) {
            const off = doc.original.rows.filter((r) => !r[10]);
            if (off.length > 1) {
              // Keep the elapsed time between observed inhibited scans. When
              // periods change, round up to another complete task interval.
              const elapsed = off.at(-1)[0] - off[0][0];
              const width = 1 + scan * Math.ceil(elapsed / scan);
              const at = aligned.faults[0].at;
              if (at + width <= job.lot.length * 1500 + 450) {
                span = width;
                const held = { ...job, faults: [{ kind: "pause", at, span }] };
                cases.push(held);
                expired = score(held);
              }
            }
          }
          cells.push({
            scan,
            bus: job.bus,
            offset,
            mismatch,
            control: ref.pass,
            at: aligned?.faults[0].at ?? null,
            clock: score(fixed),
            aligned: score(aligned),
            span,
            expired,
          });
        }
    const count = (field) => cells.filter((c) => c[field]).length;
    return {
      cells,
      cases,
      clock: count("clock"),
      aligned: count("aligned"),
      expired: count("expired"),
      eligible: cells.filter((c) => c.aligned !== null).length,
    };
  }
  // The repair also has to earn its counters at other IDs, on both kinds of
  // interruption and with different goods, phase offsets, and motion laws.
  function suite(plc, doc) {
    const cases = [];
    for (const law of [0, 1])
      for (const scan of [7, 13])
        for (const lot of ["GGR", "RGR", "RGG", "GRRG"]) {
          const job = {
            ...CellData.defaults,
            lot,
            scan,
            mismatch: law,
            bus: scan === 7 ? 5 : 11,
            rx: scan === 7 ? 2 : 7,
            tx: 4,
            offset: 2,
          };
          const ref = evaluate(plc, job);
          cases.push(job);
          for (const ticket of [1, 2, 3]) {
            const trigger = ref.ledger.claims.find((c) => c.ticket === ticket);
            for (const kind of ["pause", "link"]) {
              const at = trigger
                ? kind === "pause"
                  ? trigger.at
                  : trigger.deposit + 1
                : Math.floor((ref.trace.rows.length * ticket) / 4) * scan;
              cases.push({ ...job, faults: [{ kind, at, span: kind === "pause" ? scan : 70 }] });
            }
          }
        }
    return cases;
  }
  function schema(job) {
    require(job &&
      equal(Object.keys(job).sort(), Object.keys(CellData.defaults).sort()) &&
      Array.isArray(job.faults) &&
      job.faults.length <= 1 &&
      job.faults.every(
        (f) => f && equal(Object.keys(f).sort(), ["at", "kind", "span"]),
      ), "Invalid test settings.");
  }
  // Re-run every search and reduction decision on an external artifact.
  // The original ST and the fixed obligations are the only executable inputs.
  async function reproduce(doc, update) {
    validate(doc);
    const renewed = await search(CellAdapter.setup(doc.source, doc.mapping), doc.request, update);
    require(same(renewed, doc), "The search, reduction or stored trace has changed.");
    return renewed;
  }
  function validate(doc) {
    require(doc?.format === ticketFormat &&
      typeof doc.source === "string", "Choose a CellProof ticket regression.");
    schema(doc.job);
    schema(doc.request?.job);
    schema(doc.initial);
    const plc = CellAdapter.setup(doc.source, doc.mapping);
    require(!doc.request.job.faults.length &&
      same(plain(doc.initial), doc.request.job) &&
      same({ ...plain(doc.job), lot: doc.initial.lot }, doc.request.job) &&
      doc.initial.faults.length === 1 &&
      ["either", doc.signature.kind].includes(doc.request.kind), "Changed search settings.");
    if ("seed" in doc.request)
      require(same(doc.request.seed, doc.initial.faults[0]) &&
        doc.request.kind === doc.signature.kind, "Changed selected timing.");
    const ctl = evaluate(plc, plain(doc.job)),
      a = evaluate(plc, doc.job);
    require(same(a.trace, doc.original) &&
      same(ctl.trace, doc.control), "The original trace or control has changed.");
    const fact = hit(ctl, a);
    require(fact && same(fact, doc.signature), "The recorded incident did not reproduce.");
    require(["pause", "link"].includes(fact.kind), "Unknown fault type.");
    const initial = hit(evaluate(plc, doc.request.job), evaluate(plc, doc.initial));
    require(sameOrder(doc.initial, doc.job, fact) &&
      equal(fingerprint(initial), fingerprint(fact)), "Different initial fault.");
    const f = doc.job.faults[0],
      sample = ctl.trace.rows[indexAt(ctl.trace, fact.ticket)];
    const release = ctl.ledger.claims.find((c) => c.ticket === fact.ticket).deposit;
    let shorter = f.kind === "pause" ? (f.span * (f.span + 1)) / 2 - 1 : 0;
    if (f.kind === "link")
      for (let w = 1; w < f.span; w++) {
        shorter += Math.max(
          0,
          Math.min(sample[0] - sample[1], doc.job.lot.length * 1500 + 450 - w) - release,
        );
      }
    require(shorter === doc.search.shorter &&
      neighbors(doc.job).length === doc.search.neighbors, "Changed reduction certificate.");
    for (const c of neighbors(doc.job)) {
      const base = evaluate(plc, plain(c));
      if (!c.faults.length || !base.pass || !sameOrder(c, doc.job, fact)) continue;
      require(!equal(
        fingerprint(hit(base, evaluate(plc, c))),
        fingerprint(fact),
      ), "Nonminimal witness.");
    }
    return { plc, incident: a, control: ctl };
  }
  // The initial tests went only through ticket 4. A deliberately bad
  // controller passed them and then changed the fifth credit. Always check
  // every grade string, first clean, then with the last receipt challenged.
  function orders(plc, fix) {
    const tests = [];
    function test(job, available = true) {
      if (!available) {
        tests.push({ job, passed: false, rules: "Missing original trigger" });
        return;
      }
      const a = CellSim.custom(fix.executable(job.scan), job, false).audit;
      tests.push({ job, passed: !a.failures, rules: a.failures, home_ms: a.home, limit_ms: a.limit });
    }
    let index = 0;
    for (let length = 1; length <= 6; length++)
      for (let word = 0; word < 1 << length; word++) {
        const lot = word.toString(2).padStart(length, "0").replaceAll("0", "G").replaceAll("1", "R");
        for (const mismatch of [0, 1]) {
          const job = { ...CellData.defaults, lot, mismatch };
          const control = CellSim.custom(plc.executable(job.scan), job, false);
          test(job);
          const fault =
            (index + mismatch) % 2
              ? { kind: "link", at: control.deposit + 1, span: 90 }
              : { kind: "pause", at: control.observed, span: job.scan * 2 + 1 };
          const available =
            control.deposit !== null &&
            control.observed !== null &&
            fault.at + fault.span <= job.lot.length * 1500 + 450;
          test(available ? { ...job, faults: [fault] } : job, available);
        }
        index++;
      }
    const passed = tests.filter((t) => t.passed).length;
    return { passed, total: tests.length, tests, first: tests.find((t) => !t.passed) || null };
  }
  // Keep the job clocks, motion law, exposure and length fixed. Vary
  // only the grades. Count a timing change separately from a passing
  // comparison so a missed trigger cannot become a healthy contrast.
  function* strings(length) {
    for (let i = 0; i < 1 << length; i++)
      yield i.toString(2).padStart(length, "0").replaceAll("0", "G").replaceAll("1", "R");
  }
  function timeline(result) {
    return {
      releases: result.trace.events.filter((e) => e[1] === "deposit").map((e) => [e[2], e[0]]),
      receipts: result.ledger.claims.map((c) => [c.ticket, c.at]),
      home: result.audit.home,
    };
  }
  function gradeContext(doc) {
    const { plc, incident, control } = validate(doc);
    const { job, signature } = doc;
    const baseline = timeline(control),
      exposure = timeline(incident);
    const rows = [];
    for (const lot of strings(job.lot.length)) {
      const c = { ...job, lot };
      let healthy, challenge;
      try {
        healthy = evaluate(plc, plain(c));
        challenge = evaluate(plc, c);
      } catch (error) {
        if (lot === job.lot) throw error;
        // A trap in a different history must not erase the original
        // diagnosis. It also cannot support a pattern or pass a repair.
        rows.push({ lot, outcome: "unavailable", credited: null });
        continue;
      }
      const h = hit(healthy, challenge);
      let outcome = "other";
      if (!healthy.pass) outcome = "control";
      else if (h || challenge.pass) {
        if (!equal(timeline(healthy), baseline) || !equal(timeline(challenge), exposure))
          outcome = "shifted";
        else if (challenge.pass) outcome = "pass";
        else if (same(h, signature)) outcome = "same";
      }
      const ticket = challenge.ledger.claims.find((c) => c.ticket === signature.ticket);
      rows.push({ lot, outcome, credited: ticket?.credited ?? null });
    }
    // A pattern fixes a subset of witness positions. Test every completion
    // and preserve all tied smallest patterns. A shifted or unclassified
    // history blocks a generalization just like a counterexample does.
    const supports = [];
    const distance = (lot) => [...lot].filter((x, i) => x !== job.lot[i]).length;
    let minimum = job.lot.length;
    for (let mask = 0; mask < 1 << job.lot.length; mask++) {
      const pattern = [...job.lot].map((x, i) => (mask & (1 << i) ? x : "*"));
      const size = pattern.filter((x) => x !== "*").length;
      if (size > minimum) continue;
      const covers = (lot) => pattern.every((x, i) => x === "*" || x === lot[i]);
      if (rows.some((r) => covers(r.lot) && r.outcome !== "same")) continue;
      if (size < minimum) supports.length = 0;
      supports.push(pattern.join(""));
      minimum = size;
    }
    supports.sort();
    require(supports.length, "Original order did not reproduce on the grade panel.");
    const matches = rows.filter((r) => r.outcome === "same").length;
    const passing = rows.filter((r) => r.outcome === "pass");
    const other = rows.length - matches - passing.length;
    const exact = !other && matches === 2 ** (job.lot.length - minimum);
    const nearest = passing.sort((a, b) => distance(a.lot) - distance(b.lot))[0]?.lot ?? null;
    return {
      job,
      signature,
      baseline,
      exposure,
      rows,
      matches,
      passing: passing.length,
      other,
      supports,
      minimum,
      exact,
      nearest,
    };
  }

  // An edit can pass the default order sweep yet fail at the actual scan
  // period on a neighboring order. Exercise both the unreduced and reduced
  // schedules and their controls. Do not count duplicate jobs twice.
  function grades(plc, fix, doc) {
    const tests = [],
      seen = new Set();
    for (const base of [doc.job, doc.initial])
      for (const lot of strings(base.lot.length))
        for (const faults of [[], base.faults]) {
          const key = JSON.stringify([lot, faults.map((f) => [f.kind, f.at, f.span])]);
          if (seen.has(key)) continue;
          seen.add(key);
          const job = { ...base, lot, faults };
          const old = evaluate(plc, job).trace;
          const now = evaluate(fix, job);
          const tape = fix.tape(job, old.rows);
          const motion =
            equal(old.events, now.trace.events) &&
            now.trace.rows.every(
              (r, i) =>
                r.every((x, k) => (k >= 29 && k <= 31) || x === old.rows[i][k]) &&
                tape[i].every((x, k) => x === r[k + 24]),
            );
          tests.push({
            job,
            motion,
            passed: motion && now.pass,
            rules: motion ? now.audit.failures : "Changed motion or inputs",
            home_ms: now.audit.home,
            limit_ms: now.audit.limit,
          });
        }
    const passed = tests.filter((t) => t.passed).length;
    return { passed, total: tests.length, tests, first: tests.find((t) => !t.passed) ?? null };
  }

  function* verification(doc, source) {
    const { plc, incident, control } = validate(doc);
    const fix = CellAdapter.setup(source, doc.mapping);
    const run = evaluate(fix, doc.job);
    const outputs = fix.tape(doc.job, doc.original.rows);
    const changed = outputs.flatMap((row, i) =>
      equal(row, doc.original.rows[i].slice(24)) ? [] : [doc.original.rows[i][0]],
    );
    const motion =
      equal(doc.original.events, run.trace.events) &&
      run.trace.rows.every((r, i) => {
        const old = doc.original.rows[i];
        return (
          equal(r.slice(0, 29), old.slice(0, 29)) && r[32] === old[32] && equal(outputs[i], r.slice(24))
        );
      });
    const transport = transfer(plc, doc);
    const tests = [plain(doc.job), doc.job, ...suite(plc, doc), ...transport.cases];
    const results = tests.map((c, i) => {
      const r = i === 1 ? run : evaluate(fix, c);
      return {
        job: c,
        passed: r.pass,
        rules: r.audit.failures,
        home_ms: r.audit.home,
        limit_ms: r.audit.limit,
      };
    });
    const passed = results.filter((r) => r.passed).length;
    const initial = !!(motion && changed.length && passed === tests.length && run.pass);
    if (initial) yield { step: "orders" };
    const all = initial ? orders(plc, fix) : null;
    const context = all && all.total === 504 && all.passed === all.total ? grades(plc, fix, doc) : null;
    if (context && context.passed === context.total) yield { step: "grid" };
    const sweep =
      context && context.passed === context.total ? CellWindow.both(plc, fix, doc, control) : null;
    const cross = sweep?.passed
      ? yield* CellWindow.cross(plc, fix, doc, strings(doc.job.lot.length))
      : null;
    return {
      accepted: !!cross?.complete,
      crossed: cross,
      windows: sweep?.reports ?? null,
      window_replays: sweep?.replays ?? null,
      grades: context,
      orders: all,
      passed,
      total: tests.length,
      motion,
      changed,
      tests: results,
      transport,
      wrong: incident.ledger.wrong,
      repaired: run.ledger,
      trigger: run.trace.rows[doc.original.rows.findIndex((r) => r[0] === doc.signature.at)].slice(
        29,
        32,
      ),
    };
  }
  // The headless and interactive modes consume the same verification stream.
  function finish(iterator) {
    let step;
    do {
      step = iterator.next();
    } while (!step.done);
    return step.value;
  }
  async function interactive(iterator, progress) {
    let step = iterator.next();
    while (!step.done) {
      await progress(step.value);
      step = iterator.next();
    }
    return step.value;
  }
  function verify(doc, source) {
    return finish(verification(doc, source));
  }
  function to64(text) {
    const bytes = new TextEncoder().encode(text);
    let raw = "";
    for (let i = 0; i < bytes.length; i += 8192)
      raw += String.fromCharCode(...bytes.subarray(i, i + 8192));
    return btoa(raw);
  }
  const from64 = (s) =>
    new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(
      Uint8Array.from(atob(s), (c) => c.charCodeAt(0)),
    );
  const portable = (doc) =>
    from64(CellData.testPage).replace("REPLACE_" + "TICKET_DATA", to64(JSON.stringify(doc)));
  const runner = (doc) => from64(CellData.ci).replace("REPLACE_" + "CI_DATA", to64(JSON.stringify(doc)));
  function read(text) {
    const matches = Array.from(
      text.matchAll(
        /<script id="ticket-data" type="application\/octet-stream">([A-Za-z0-9+/=]+)<\/script>/g,
      ),
    );
    require(matches.length <= 1, "Expected a unique regression.");
    const match = matches[0];
    return JSON.parse(match ? from64(match[1]) : text.replace(/^\uFEFF/, ""));
  }
  async function input(file, max = 262144) {
    require(file && file.size <= max, "Choose a file smaller than " + max / 1024 + " KiB.");
    return new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(await file.arrayBuffer());
  }
  globalThis.CellTrial = Object.freeze({
    search,
    evaluate,
    inspect,
    hit,
    validate,
    reproduce,
    verification,
    finish,
    interactive,
    verify,
    gradeContext,
    orders,
    suite,
    transfer,
    retime,
    portable,
    runner,
    read,
    input,
    neighbors,
    check,
  });
})();
