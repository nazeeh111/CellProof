/* Inject the same DOM and formatting helpers in the studio and portable
 * review. A return map is local to a single tested source and order. */
globalThis.CellReturnView = function (helpers) {
  "use strict";
  const { $, put, node, action, time, ticket, tally, json, table, wait } = helpers;
  // Rows are individual start times. Bands are closed integer duration
  // ranges. The cursor always executes the exact placement again, including
  // physical motion, instead of displaying a representative's trace.
  function checking(progress) {
    if (progress.step === "orders") return "Checking the other work orders…";
    if (progress.step === "grid") return "Testing pauses and link gaps during the return stroke…";
    return (
      "Testing " +
      progress.lot +
      " · " +
      progress.checked.toLocaleString("en-US") +
      " placements on other orders…"
    );
  }
  function returnView(record, source, grids, label, save, standalone, selectedKind) {
    const modes = CellWindow.order(record);
    const kind = selectedKind || modes.find((k) => grids[k].first) || modes[0];
    const doc = CellWindow.template(record, kind);
    const window = grids[kind];
    const panel = $("returnPanel");
    panel.hidden = false;
    const mask = doc.job.faults[0],
      { plc, fix, control } = CellWindow.setup(doc, source);
    const gap = mask.kind === "pause" ? "Pause" : "Link gap";
    const axis = window.rows[0].runs.at(-1)[1];
    const name = { pass: "Pass", wrong: "Wrong ID", motion: "Changed motion or inputs" };
    const result = (k) => name[k] || k;
    const color = (a, b) =>
      b === "pass"
        ? a === "pass"
          ? "clear"
          : "fixed"
        : a === "pass"
          ? "new"
          : b === "wrong"
            ? "wrong"
            : "other";
    const fault = (t, w) => CellWindow.fault(doc, t, w);
    const run = (f) => CellWindow.probe(plc, fix, doc, control, f);
    const located = window.rows.find((x) => x.at === mask.at);
    const included = located && mask.span <= located.runs.at(-1)[1];
    const anchor = record.otherOrder ? window.first : window.at_recorded_start || window.first;
    const focus = anchor?.job.faults[0] || (included ? mask : fault(window.rows[0].at, 1));
    const head = window.passed === window.total ? "All placements passed" : "The change still fails";
    const note = anchor
      ? " First rejection " +
        (!record.otherOrder && window.at_recorded_start ? "at the recorded start" : "by duration") +
        " · " +
        time(focus.at) +
        " + " +
        time(focus.span) +
        " · " +
        result(anchor.edit) +
        "."
      : "";
    panel.innerHTML = `
      <div class="cpActions" id="returnKinds" role="group" aria-label="Compare the two disturbances"></div>
      <div class="cpKicker" id="returnLabel"></div>
      <h3 id="returnHeading"></h3>
      <p id="returnSummary"></p><p id="returnScope" class="note"></p>
      <div class="cpLegend">
        <span><i class="clear"></i>Both pass</span><span><i class="fixed"></i>Corrected</span>
        <span><i class="wrong"></i>Wrong ID</span><span><i class="new"></i>New failure</span>
        <span><i class="other"></i>Other rejection</span>
      </div>
      <div class="cpMatrix" id="returnMatrix" role="group" aria-label="Start and duration in milliseconds"></div>
      <div class="cpControls">
        <strong id="returnPosition"></strong>
        <button type="button" id="shorterPulse" aria-label="One millisecond shorter">−</button>
        <input id="pulseWidth" type="range" step="1" min="1" aria-label="Duration in milliseconds">
        <button type="button" id="longerPulse" aria-label="One millisecond longer">+</button>
      </div>
      <div id="returnJumps" class="cpActions"></div>
      <p id="returnReading" role="status"></p><p class="note" id="returnDifference"></p>
      <div id="returnTrace" class="cpScroll"></div>
      <div id="returnActions" class="cpActions"></div>
      <p id="reductionStatus" role="status" class="note"></p>
      <div id="nextTests" class="cpActions"></div>`;
    for (const mode of modes) {
      const grid = grids[mode];
      const tab = action(
        (mode === "pause" ? "Pause" : "Link gap") + " · " + grid.passed + " / " + grid.total,
        () => {
          returnView(record, source, grids, label, save, standalone, mode);
          $("returnKind-" + mode).focus();
        },
      );
      tab.id = "returnKind-" + mode;
      tab.setAttribute("aria-pressed", String(mode === kind));
      $("returnKinds").append(tab);
    }
    put(
      "returnLabel",
      gap +
        " · " +
        label +
        " · ticket " +
        ticket(window.ticket) +
        (record.otherOrder
          ? " · Comparison order"
          : kind === modes[0]
            ? " · Recorded trigger"
            : " · Other trigger"),
    );
    put("returnHeading", head + " · " + window.passed + " / " + window.total);
    put(
      "returnSummary",
      window.original_wrong +
        " original wrong credits · " +
        window.remaining_wrong +
        " after the edit · " +
        window.regressions +
        " newly failing placements." +
        note,
    );
    put(
      "returnScope",
      "Order " +
        doc.job.lot +
        ". Each row starts after release at " +
        time(window.release_ms) +
        " and no later than the first eligible scan. Interruptions end by " +
        time(window.end_ms) +
        ", the earliest possible return. Select a row and move the duration one millisecond at a time." +
        (included || record.otherOrder
          ? ""
          : " The recorded pulse lies outside this grid and is checked separately."),
    );
    const slider = $("pulseWidth"),
      matrix = $("returnMatrix");
    const header = node("div", null, "cpAxis");
    header.append(
      node("span", "Start"),
      node("span", "1  ·  duration in ms  ·  " + axis),
      node("span", "Max"),
    );
    matrix.append(header);
    const buttons = new Map();
    let selected = focus;
    for (const { at, runs } of window.rows) {
      const track = node("span", null, "cpTrack");
      const button = action("", (ev) => {
        const rect = track.getBoundingClientRect?.();
        const max = runs.at(-1)[1];
        const position =
          ev?.detail > 0 && rect?.width && ev.clientX >= rect.left && ev.clientX < rect.right
            ? 1 + Math.floor(((ev.clientX - rect.left) * axis) / rect.width)
            : selected.span;
        choose(fault(at, Math.min(max, position)));
      });
      const ranges = [];
      for (const [lo, hi, before, after] of runs) {
        const stripe = node("span", null, color(before, after));
        stripe.style.width = (100 * (hi - lo + 1)) / axis + "%";
        stripe.title = lo + "–" + hi + " ms · " + result(before) + " → " + result(after);
        ranges.push(stripe.title);
        track.append(stripe);
      }
      button.className = "cpAxis";
      button.setAttribute("aria-label", "Start " + at + " ms. " + ranges.join(". "));
      button.append(node("span", String(at)), track, node("span", String(runs.at(-1)[1])));
      buttons.set(at, { button, track, runs });
      matrix.append(button);
    }
    const marker = node("span", null, "cpCursor");
    const jump = (text, f) => $("returnJumps").append(action(text, () => choose(f)));
    if (included)
      jump(
        kind === modes[0] && !record.otherOrder ? "Recorded duration" : "Same start and duration",
        mask,
      );
    if (anchor) jump("First rejection", focus);
    if (window.first && window.first.job.faults[0].at !== focus.at)
      jump("Shortest rejection", window.first.job.faults[0]);
    const stem = doc.mapping.pou + "-" + doc.job.lot + "-" + mask.kind;
    function explain(r, status, label) {
      const c = r.ledger.wrong || r.ledger.claims.find((x) => x.ticket === window.ticket);
      let blocked = 0;
      if (c)
        for (let i = c.scan - 1; i >= 0; i--) {
          const r0 = r.trace.rows[i];
          if (r0[10] && r0[11]) break;
          blocked++;
        }
      return [
        label,
        result(status),
        c ? blocked : "—",
        time(c?.at),
        c ? ticket(c.ticket) + " → " + ticket(c.credited) : "—",
        tally(r.ledger.final),
        time(r.audit.home),
      ];
    }
    function choose(f) {
      selected = f;
      const { button, track, runs } = buttons.get(f.at);
      for (const v of buttons.values())
        v.button.setAttribute("aria-pressed", String(v.button === button));
      track.append(marker);
      marker.style.left = (100 * (f.span - 0.5)) / axis + "%";
      slider.max = runs.at(-1)[1];
      slider.value = f.span;
      slider.setAttribute("aria-valuetext", time(f.span));
      $("shorterPulse").disabled = f.span === 1;
      $("longerPulse").disabled = f.span === +slider.max;
      put("returnPosition", time(f.at) + " + " + time(f.span));
      const { a, b, result: v } = run(f);
      const band = runs.find(([lo, hi]) => lo <= f.span && f.span <= hi);
      if (v.original !== band[2] || v.edit !== band[3])
        throw Error("Exact replay disagrees with this timing band.");
      const rows = [explain(a, v.original, "Original · " + time(f.span))];
      const previous = f.span > 1 ? run(fault(f.at, f.span - 1)) : null;
      if (previous) rows.push(explain(previous.b, previous.result.edit, "Edit · " + time(f.span - 1)));
      rows.push(explain(b, v.edit, "Edit · " + time(f.span)));
      const c = b.ledger.wrong;
      const contrast =
        previous && previous.result.edit !== v.edit
          ? "Increasing the duration from " +
            time(f.span - 1) +
            " to " +
            time(f.span) +
            " changes " +
            result(previous.result.edit) +
            " to " +
            result(v.edit) +
            ". "
          : "";
      put(
        "returnReading",
        contrast +
          (v.edit === "wrong"
            ? "Ticket " +
              ticket(c.ticket) +
              " earned the credit at " +
              time(c.at) +
              ". The edit wrote " +
              ticket(c.credited) +
              ". Final counts still match."
            : result(v.edit) + " at this duration. Physical totals · " + tally(b.ledger.physical) + "."),
      );
      let why = "";
      if (previous) {
        const t = f.at + f.span - 1;
        const earlier = previous.b.trace.rows;
        const first = b.trace.rows.findIndex((r, i) =>
          r.some((x, k) => k >= 10 && k < 24 && x !== earlier[i][k]),
        );
        if (first !== -1) {
          const row = b.trace.rows[first],
            prior = earlier[first];
          const signals = doc.control.fields
            .slice(10, 24)
            .flatMap((field, k) =>
              row[k + 10] === prior[k + 10]
                ? []
                : [field.slice(3) + " " + prior[k + 10] + " → " + row[k + 10]],
            );
          const sample = f.kind === "link" && earlier.some((r) => r[1] >= 0 && r[0] - r[1] === t);
          why =
            (sample
              ? "The extra millisecond blocks the bus image sampled at " + time(t) + ". "
              : f.kind === "pause" && t % doc.job.scan === 0
                ? "The extra millisecond inhibits the scan at " + time(t) + ". "
                : "") +
            "First changed input at " +
            time(row[0]) +
            " · " +
            signals.join(", ") +
            ".";
        } else {
          why = "All PLC inputs match the shorter replay.";
          if (previous.b.audit.home !== b.audit.home)
            why +=
              " Return changes from " + time(previous.b.audit.home) + " to " + time(b.audit.home) + ".";
          else if (v.edit !== previous.result.edit)
            why +=
              " Completion limit changes from " +
              time(previous.b.audit.limit) +
              " to " +
              time(b.audit.limit) +
              ".";
        }
      }
      put("returnDifference", why);
      table(
        $("returnTrace"),
        [
          "Replay",
          "Result",
          "Prior inhibited scans",
          "Credit scan",
          "Due → posted",
          "Final report",
          "Home",
        ],
        rows,
        "Exact replays including one millisecond shorter when available",
      );
      const buttonsHere = $("returnActions"),
        next = $("nextTests");
      buttonsHere.replaceChildren();
      next.replaceChildren();
      put("reductionStatus", "");
      if (v.edit === "wrong") {
        const reduce = action("Reduce this failure", async () => {
          const alive = () => reduce.isConnected && selected === f;
          reduce.disabled = true;
          const notify = async (x) => {
            if (!alive()) throw Error("Timing selection changed.");
            put("reductionStatus", "Checking the new failure · " + x.simulations + " simulations…");
            await wait();
            if (!alive()) throw Error("Timing selection changed.");
          };
          try {
            await notify({ simulations: 0 });
            const child = await CellWindow.reduce(doc, source, f, notify);
            if (!alive()) return;
            const tag = stem + "-follow-up";
            put(
              "reductionStatus",
              "Reduced to " +
                child.job.lot +
                " · " +
                time(child.job.faults[0].span) +
                ". Checked " +
                child.search.shorter +
                " shorter intervals. These files include your tested source. Keep the original test too.",
            );
            next.append(
              action("CI test · Node", () =>
                save(tag + ".mjs", CellTrial.runner(child), "text/javascript"),
              ),
              action("Test JSON", () => save(tag + ".json", JSON.stringify(child) + "\n")),
            );
            if (!standalone)
              next.prepend(
                action("Regression HTML", () =>
                  save(tag + ".html", CellTrial.portable(child), "text/html"),
                ),
              );
            const trace = action("Trace the failed edit", () => {
              try {
                const why = CellCauses.explain(child);
                const path = why.chain.map(
                  (v) =>
                    time(v.at) +
                    (v.line ? " · line " + v.line : "") +
                    " · " +
                    (v.text || v.name) +
                    " → " +
                    v.value,
                );
                trace.replaceWith(node("pre", path.join("\n")));
              } catch (error) {
                trace.replaceWith(node("span", error.message, "note"));
              }
            });
            trace.id = "followTrace";
            next.append(trace);
            return child;
          } catch (err) {
            if (alive()) {
              put("reductionStatus", err.message);
              reduce.disabled = false;
            }
          }
        });
        reduce.id = "reduceRemaining";
        reduce.className = "primary";
        buttonsHere.append(reduce);
      }
      buttonsHere.append(
        action("Save selected job", () => save(stem + "-selected.json", json(b.trace.case))),
        action("Save timing map", () => save(stem + "-windows.json", json(grids))),
      );
    }
    slider.oninput = () => choose(fault(selected.at, +slider.value));
    $("shorterPulse").onclick = () => choose(fault(selected.at, selected.span - 1));
    $("longerPulse").onclick = () => choose(fault(selected.at, selected.span + 1));
    choose(focus);
  }

  function maps(doc, source, r, label, save, standalone) {
    const bar = $("orderMap");
    bar.hidden = !r.crossed;
    if (!r.crossed) {
      returnView(doc, source, r.windows, label, save, standalone);
      return;
    }
    const bad = r.crossed.first;
    const order = node("select", null);
    order.id = "windowOrder";
    order.setAttribute("aria-label", "Order for the timing map");
    const lots = [doc.job.lot, ...r.crossed.orders.map((o) => o.lot)];
    const chosen = bad?.job.lot ?? doc.job.lot;
    for (const lot of lots) {
      const opt = node(
        "option",
        lot + (lot === doc.job.lot ? " · Recorded" : lot === bad?.job.lot ? " · Failed" : ""),
      );
      opt.value = lot;
      opt.selected = lot === chosen;
      order.append(opt);
    }
    const count = r.crossed.checked + r.windows.pause.total + r.windows.link.total;
    const hint = node(
      "span",
      count.toLocaleString("en-US") +
        " placements across " +
        lots.length +
        " orders" +
        (bad ? " before stopping at a rejection." : "."),
      "note",
    );
    bar.replaceChildren(node("strong", "Inspect order"), order, hint);
    function choose(lot) {
      if (lot === doc.job.lot) {
        returnView(doc, source, r.windows, label, save, standalone);
        return;
      }
      const mode = bad?.job.lot === lot ? bad.job.faults[0].kind : doc.signature.kind;
      const other = CellWindow.onOrder(doc, lot, mode);
      other.otherOrder = true;
      const { plc, fix, control } = CellWindow.setup(other, source);
      const grids = CellWindow.both(plc, fix, other, control).reports;
      returnView(other, source, grids, label, save, standalone);
    }
    order.onchange = async () => {
      const lot = order.value;
      order.disabled = true;
      if ($("returnHeading")) put("returnHeading", "Replaying " + lot + "…");
      await wait();
      if (!order.isConnected) return;
      try {
        choose(lot);
      } catch (error) {
        $("returnPanel").replaceChildren(
          node("p", "Cannot display this order. " + error.message, "bad"),
        );
      } finally {
        order.disabled = false;
      }
    };
    choose(chosen);
  }
  return Object.freeze({ checking, maps });
};
