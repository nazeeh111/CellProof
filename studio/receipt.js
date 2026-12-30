/* Shared review for the studio and the self-contained regression page.
 * All source and imported data are inserted as text, never as markup. */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const put = (id, s) => {
    $(id).textContent = s;
  };
  const time = (t) => (t === null || t === undefined ? "—" : t.toLocaleString("en-US") + " ms");
  const ticket = (i) => (i ? "#" + i : "—");
  const tally = (a) => a[0] + " good · " + a[1] + " reject";
  const json = (value) => JSON.stringify(value, null, 2) + "\n";
  const yes = (v) => (v ? "Yes" : "No");
  const wait = () => new Promise((resolve) => setTimeout(resolve, 0));
  function node(tag, value, cls = "") {
    const e = document.createElement(tag);
    if (value !== null) e.textContent = value;
    e.className = cls;
    return e;
  }
  function action(text, handler) {
    const b = node("button", text);
    b.type = "button";
    b.onclick = handler;
    return b;
  }
  function table(root, head, rows, label) {
    const el = node("table", null, "cpTable");
    el.setAttribute("aria-label", label);
    const add = (parent, tag, cells) => {
      const tr = node("tr", null);
      for (const v of cells) {
        const c = node(tag, null);
        if (v && typeof v === "object" && v.nodeType) c.append(v);
        else c.textContent = v;
        tr.append(c);
      }
      parent.append(tr);
    };
    const th = node("thead", null),
      tbody = node("tbody", null);
    add(th, "th", head);
    for (const row of rows) add(tbody, "td", row);
    el.append(th, tbody);
    root.replaceChildren(el);
  }
  const { checking, maps } = CellReturnView({
    $,
    put,
    node,
    action,
    time,
    ticket,
    tally,
    json,
    table,
    wait,
  });
  function render(e, doc, save, options = {}) {
    const mask = doc.job.faults[0],
      sig = doc.signature,
      a = CellTrial.inspect(doc.original);
    const tag = doc.mapping.pou + "-" + sig.kind;
    const original = doc.original,
      ref = doc.control;
    const i = original.rows.findIndex((r) => r[0] === sig.at);
    const now = original.rows[i],
      end = original.rows.at(-1);
    const isLink = mask.kind === "link";
    let approved = null,
      editing = 0;
    e.hidden = false;
    e.innerHTML = `
      <div class="cpTitle"><div><div id="caseMark" class="cpKicker"></div><h1 id="creditHeadline"></h1>
        <p id="creditDetail"></p></div>
        <button id="regression" class="primary">Export regression</button></div>
      <div class="cpSteps" id="creditSteps"></div>
      <div class="cpPair">
       <section class="panel">
        <div class="panelHead"><h2>Recorded transfer</h2><strong id="atCredit" class="atTime"></strong></div>
        <canvas id="receiptCell" aria-label="Simulated physical workpieces at the selected scan"></canvas>
        <div class="cpControls"><button id="backCredit" aria-label="Previous recorded scan">−</button>
          <input type="range" min="0" step="1" id="seekCredit" aria-label="Scan on the original recording">
          <button id="nextCredit" aria-label="Next recorded scan">+</button>
          <button class="text" id="toCredit">Wrong credit</button>
        </div><div class="cpScroll" id="compareCredit"></div>
       </section>
       <section class="panel inner">
        <h2>Where the ID came from</h2><p id="traceScope" class="note"></p>
        <div class="cpPaths" id="creditPath"></div>
        <p id="causeSummary"></p>
        <details><summary>Test other explanations</summary>
          <p class="note" id="causeAlternative"></p>
          <p class="note">Each test reverses one branch decision once, on a fresh copy of the same recorded inputs. All nine outputs are checked through the idle tail.</p>
          <div class="cpScroll" id="alternatives"></div>
          <h3>Branch inputs at execution</h3><pre id="conditionValues"></pre>
        </details>
       </section>
      </div>
      <section class="panel inner">
        <h2>Which grades matter at this timing?</h2>
        <p id="gradeOutcome" class="summary"></p>
        <p id="gradeContrast" class="note"></p><div id="gradeActions" class="cpActions"></div>
        <details><summary>Review every order of this length</summary>
          <p id="gradePatterns"></p>
          <div id="gradeRows" class="cpScroll"></div>
        </details>
      </section>
      <section class="panel inner">
        <h2>Which stored value carried the error?</h2>
        <p id="stateSummary" class="summary"></p>
        <p class="note" id="stateScope"></p>
        <div id="stateExchange">
          <div class="cpLanes" aria-live="polite">
            <div id="restoreTrial"></div><div id="introduceTrial"></div>
          </div>
          <details><summary>Compare internal values on both recordings</summary>
            <p class="note">Select a row to see the exchange. M is the bit an edge detector remembers from its previous call. Q is a standard block’s Boolean output.</p>
            <div id="stateTrials" class="cpScroll"></div>
            <h3 id="stateFields"></h3><pre id="stateDirection"></pre>
            <p class="note">Check this separately on trusted source with MATIEC after saving the original and test JSON.</p>
            <pre id="stateCommand"></pre>
          </details>
        </div>
      </section>
      <section class="panel inner">
        <div class="cpTitle"><div><h2>Check a change against this trace</h2>
        <p class="note" id="testScope"></p></div>
        <div class="cpActions"><input hidden type="file" accept=".st,.txt" id="editedFile">
        <button class="primary" id="chooseEdit">Check my .st file</button>
        <button id="pasteEdit">Edit a copy</button></div></div>
        <div id="copyEditor" hidden><label for="candidateST">Working copy · your original stays unchanged</label>
        <textarea id="candidateST" rows="12" spellcheck="false" autocapitalize="off"></textarea>
        <div class="cpActions"><button id="runEdit" class="primary">Test this edit</button>
        <button id="closeEdit">Close editor</button></div></div>
        <div class="cpResult" id="editStatus" role="status" hidden></div>
        <div class="cpActions" id="editActions"></div>
        <div id="orderMap" class="cpActions" hidden></div>
        <section id="returnPanel" hidden></section>
        <details id="testDetails" hidden><summary>Individual results</summary>
          <div class="cpScroll" id="editRows"></div></details>
        <details id="suggestion" open><summary>Review a proposed edit</summary>
          <p class="note" id="proposalText"></p>
          <pre id="proposalDiff" hidden></pre><div id="candidateActions" class="cpActions"></div>
        </details>
      </section>
      <section class="panel inner">
        <h2>Would the same failure survive a clock change?</h2>
        <p id="transferHeading"></p><div class="cpLanes" id="laneTotals"></div>
        <details><summary>Inspect the 12 clock settings</summary>
        <p class="note" id="transferDetails"></p>
        <div class="cpScroll" id="transferTable"></div></details>
      </section>
      <section class="panel inner">
        <h2>Replay package</h2>
        <p id="reduction"></p>
        <p class="note">The regression includes the complete original source, signal map and simulated traces. Keep it local for private controllers. It contains no plant connection.</p>
        <div class="cpActions" id="saveParts"></div>
        <details><summary>Run in continuous integration</summary>
          <p class="note">Save the CI test next to your own correction. Use Node 18 or later. The test carries the original source and simulator. Run only reviewed test files.</p>
          <pre>node regression.mjs --baseline
node regression.mjs my-fix.st</pre>
          <p class="note">Exit 0 indicates a reproduced baseline or a passing edit. Exit 1 rejects the edit. Exit 2 means the check could not run.</p></details>
        <details><summary>Independently recompile with MATIEC</summary>
          <p class="note">From a CellProof checkout, save the JSON, original and your trusted correction in one folder. Use a local development environment with the compiler installed. Never compile an untrusted file natively.</p>
          <pre id="nativeCommand"></pre></details>
        <details><summary>Inspect the frozen requirements and original code</summary>
          <pre id="fixedRules"></pre><pre id="rawST"></pre></details>
      </section>`;
    const first = doc.initial.faults[0],
      why = options.why;
    const write = (filename, text, type = "text/plain") => save(filename, text, type);
    const suffix = isLink ? "Delayed receipt" : "Pause";
    put("caseMark", doc.mapping.pou + " · " + suffix + " · " + doc.job.lot + " · reproduced");
    put(
      "creditHeadline",
      "Ticket " + ticket(sig.ticket) + " landed. The controller credited " + ticket(sig.credited) + ".",
    );
    put(
      "creditDetail",
      "Both finish with " +
        tally(a.final) +
        ". " +
        (end[31] === doc.job.lot.length
          ? "Even the final ID is correct."
          : "The final ID is still wrong.") +
        " The original violates the credit rule on " +
        a.mismatches.length +
        " scan" +
        (a.mismatches.length === 1 ? "." : "s."),
    );
    const milestones = [
      [
        a.wrong.deposit,
        "Physical release",
        ticket(sig.ticket) + " to " + (a.wrong.bin === "G" ? "good" : "reject"),
      ],
      [mask.at, isLink ? "Link silent" : "Permit off", time(mask.span) + " interval"],
      [a.wrong.sample, "Bus sample", "Receipt " + ticket(now[23])],
      [sig.at, "Credit posted", "ID " + ticket(sig.credited) + " instead of " + ticket(sig.ticket)],
    ];
    for (const [at, label, info] of milestones.sort((a, b) => a[0] - b[0])) {
      const b = action("", () => seek(Math.ceil(at / doc.job.scan)));
      b.append(node("span", label), node("strong", time(at)), node("span", info));
      $("creditSteps").append(b);
    }
    const range = $("seekCredit");
    range.max = String(original.rows.length - 1);
    let chosen = i,
      comparison = null;
    function seek(j) {
      chosen = Math.max(0, Math.min(j, original.rows.length - 1));
      range.value = String(chosen);
      const row = original.rows[chosen],
        ctl = ref.rows[chosen];
      put("atCredit", time(row[0]));
      $("backCredit").disabled = chosen === 0;
      $("nextCredit").disabled = chosen === original.rows.length - 1;
      const vals = (name, r) => [
        name,
        ticket(r[6]),
        ticket(r[23]),
        r[10] ? (r[11] ? "Fresh" : "Stale") : "Paused",
        r[29] + " / " + r[30],
        ticket(r[31]),
      ];
      const rows = [vals("No fault", ctl), vals("Original", row)];
      if (comparison) rows.push(vals(comparison.case.lot, comparison.rows[chosen]));
      if (approved) rows.push(vals("Edit", approved.rows[chosen]));
      table(
        $("compareCredit"),
        ["Run", "Landed", "Receipt", "Input", "G / R", "Credit"],
        rows,
        "Comparison at the same clock time",
      );
      Twin.draw($("receiptCell"), row, original.events, doc.job.lot, 0.58);
    }
    range.oninput = () => seek(+range.value);
    $("toCredit").onclick = () => seek(i);
    $("backCredit").onclick = () => seek(chosen - 1);
    $("nextCredit").onclick = () => seek(chosen + 1);
    seek(i);
    const canvas = $("receiptCell");
    if (typeof ResizeObserver !== "undefined") {
      const observer = new ResizeObserver(() => {
        if (!canvas.isConnected) observer.disconnect();
        else if (canvas.clientWidth) seek(chosen);
      });
      observer.observe(canvas);
    }
    const saveHtml = () => write(tag + ".html", CellTrial.portable(doc), "text/html");
    $("regression").hidden = !!options.standalone;
    $("regression").onclick = saveHtml;
    const originalName = CellST.parse(doc.source).name + ".st";
    $("saveParts").append(
      action("CI test · Node", () => write("regression.mjs", CellTrial.runner(doc), "text/javascript")),
      action("Test JSON", () => save(tag + ".json", JSON.stringify(doc) + "\n")),
      action("Original ST", () => write(originalName, doc.source)),
      action("Signal map", () => save("signals.json", json(doc.mapping))),
      action("Adapter C", () =>
        write("adapter.c", CellAdapter.adapter(CellST.parse(doc.source), doc.mapping)),
      ),
      action("Scan CSV", () =>
        write(
          tag + ".csv",
          [original.fields, ...original.rows].map((row) => row.join(",")).join("\n") + "\n",
          "text/csv",
        ),
      ),
    );
    put(
      "nativeCommand",
      "make bootstrap tcp\npython3 -m checks.dropin " +
        tag +
        ".json --original " +
        originalName +
        " --fix my-fix.st --wire",
    );
    put("fixedRules", CellData.contract.require.join("\n"));
    put(
      "rawST",
      doc.source
        .split("\n")
        .map((line, n) => String(n + 1).padStart(4) + "  " + line)
        .join("\n"),
    );
    put(
      "reduction",
      doc.initial.lot +
        " → " +
        doc.job.lot +
        " · " +
        time(first.span) +
        " → " +
        time(mask.span) +
        " · " +
        doc.search.simulations +
        " simulations. No one-item deletion or edge trim preserves the same mismatched IDs and grade history." +
        (doc.search.shorter
          ? " Checked " +
            doc.search.shorter +
            (isLink
              ? " shorter post-release intervals through the first healthy sample."
              : " shorter subintervals of this pause.")
          : ""),
    );
    const lag = sig.lag;
    put(
      "causeAlternative",
      "The undisturbed run passes. " +
        (lag.same_release
          ? "The physical release is identical. "
          : "The physical release time also changed. ") +
        "A fresh receipt first appears at " +
        time(lag.observed) +
        " compared with " +
        time(lag.normal) +
        " in the control. The receiver shows the correct ID at the bad credit. Both trays match the order.",
    );
    if (why) {
      put(
        "traceScope",
        why.scans +
          " instrumented scans matched every original output. Select a definition to inspect its scan.",
      );
      for (const n of why.chain) {
        const b = action("", () => seek(Math.floor(n.at / doc.job.scan)));
        b.append(
          node("span", time(n.at) + (n.line ? " · line " + n.line : "")),
          node("code", n.text || n.name),
          node("strong", String(n.value)),
        );
        $("creditPath").append(b);
      }
      const origin = why.chain.find(
        (n) => n.role === "receipt" && n.sample !== null && n.at < sig.at && n.value === sig.credited,
      );
      if (origin)
        $("creditPath").append(
          node(
            "p",
            "The saved receipt was sampled at " +
              time(origin.sample) +
              ". The bus now shows " +
              ticket(why.visible) +
              ".",
            "note",
          ),
        );
      const branch = why.experiments.find((g) => g.isolates);
      put(
        "causeSummary",
        branch
          ? "Reversing “" +
              branch.text +
              "” once at " +
              time(branch.at) +
              " corrects every ID on this tape. Commands, phase and both counts stay identical."
          : "No single tested branch isolated this credit while preserving the other outputs.",
      );
      table(
        $("alternatives"),
        ["Decision", "Scan", "All IDs correct", "Other outputs identical"],
        why.experiments.map((g) => [
          "L" + g.line + " · " + g.text,
          time(g.at),
          g.error || yes(g.all_ids),
          g.error ? "—" : yes(g.other_outputs),
        ]),
        "Single branch experiments",
      );
      put(
        "conditionValues",
        why.conditions
          .map(
            (g) =>
              time(g.at) +
              " · L" +
              g.line +
              "  " +
              g.text +
              " = " +
              g.value +
              "\n" +
              g.operands
                .map(
                  (v) =>
                    "   " +
                    v.name +
                    " = " +
                    v.value +
                    "  ·  " +
                    (v.text ? v.text + " · " : "") +
                    time(v.at),
                )
                .join("\n"),
          )
          .join("\n") + (why.truncated ? "\nPartial history." : ""),
      );
      $("saveParts").append(action("Decision trace", () => save(tag + "-decisions.json", json(why))));
    } else put("traceScope", options.traceError || "Line-level tracing unavailable.");
    function showSwaps(analysis) {
      const found = analysis.tests.filter((r) => r.bidirectional);
      const names = (row) => row.changes.map((v) => v.field).join(" + ");
      const qualifier = analysis.tests.some((t) => t.error) ? " Some variants could not run." : "";
      put(
        "stateSummary",
        found.length
          ? names(found[0]) +
              " moved the error in both directions." +
              (found.length > 1 ? " " + found.length + " tested alternatives did this." : "") +
              qualifier
          : "No tested exchange moved this error both ways." + qualifier,
      );
      put(
        "stateScope",
        "Compared " +
          analysis.private_words +
          " private values before ticket " +
          ticket(sig.ticket) +
          ". " +
          analysis.differences +
          " differed. Each trial exchanges only observed values between new copies of the two recordings. Inputs and mapped outputs cannot be exchanged. " +
          (analysis.pairs
            ? "All " + analysis.pairs + " pairs of differing values were also tested. "
            : "") +
          (analysis.differences > 24 ? "Only the first 24 differences were tried. " : "") +
          (analysis.tests.some((t) => t.changes.length > 2)
            ? "Larger sets were tested through size " +
              Math.max(...analysis.tests.map((t) => t.changes.length)) +
              ". "
            : "") +
          "A match here is specific to these two histories.",
      );
      const delta = (row) => row.changes.map((v) => v.healthy + " / " + v.incident).join(" · ");
      function focus(r) {
        put("stateFields", names(r));
        put(
          "stateDirection",
          r.changes
            .map(
              (v) =>
                v.field + "   " + v.healthy + " healthy   /   " + v.incident + " after interruption",
            )
            .join("\n"),
        );
        for (const [el, result, at, expected] of [
          ["restoreTrial", r.restore, analysis.incident_ms, sig.ticket],
          ["introduceTrial", r.introduce, analysis.healthy_ms, sig.credited],
        ]) {
          const b = $(el);
          b.replaceChildren();
          if (!result) {
            b.append(node("span", r.error || "Unavailable"));
            continue;
          }
          const restore = el === "restoreTrial";
          const keep = result.other_outputs;
          const supports = keep && result.credited === expected && (!restore || result.all_ids);
          b.append(
            node(
              "span",
              (restore ? "Fault with healthy value" : "Control with interrupted value") +
                " · " +
                time(at),
            ),
            node("strong", "Credit " + ticket(result.credited)),
            node(
              "small",
              supports
                ? restore
                  ? "Every ID restored"
                  : "Same error introduced"
                : "Did not isolate the error",
            ),
            node("small", keep ? "Other eight outputs unchanged" : "Other outputs changed"),
          );
        }
      }
      if (analysis.tests.length) {
        const selected = found[0] || analysis.tests[0];
        focus(selected);
        table(
          $("stateTrials"),
          ["Values exchanged", "Clean / fault", "Restores IDs", "Creates error", "Both ways"],
          analysis.tests.map((r) => [
            action(names(r), () => focus(r)),
            delta(r),
            r.restore ? yes(r.restore.all_ids && r.restore.other_outputs) : "—",
            r.introduce ? yes(r.introduce.other_outputs && r.introduce.credited === sig.credited) : "—",
            node("strong", yes(r.bidirectional), r.bidirectional ? "ok" : ""),
          ]),
          "Matched input tapes with observed private values exchanged",
        );
      } else $("stateExchange").hidden = true;
      $("saveParts").append(
        action("State comparisons", () => save(tag + "-state.json", json(analysis))),
      );
      put(
        "stateCommand",
        "python3 -m checks.state_transfer " + tag + ".json --original " + originalName,
      );
    }
    try {
      showSwaps(CellCauses.transfer(doc));
    } catch (error) {
      put("stateSummary", "State comparison unavailable. " + error.message);
      $("stateExchange").hidden = true;
    }
    function renderTransfer(t) {
      const hit = (n) => (n === null ? "—" : n ? "Hit" : "Miss");
      const stats = [
        ["Same clock", t.clock, "Fixed time and duration"],
        ["Aligned", t.aligned, "Same duration"],
      ];
      const third = t.cells.some((c) => c.span !== null),
        name = isLink ? "Until stale" : "Elapsed pause";
      if (third) stats.push([name, t.expired, "Variable duration"]);
      put(
        "transferHeading",
        "Each hit requires the original controller to pass the healthy order and then credit the same wrong ID with matching final totals.",
      );
      for (const [name, count, detail] of stats) {
        const b = node("div", null);
        b.append(
          node("span", name),
          node("strong", count + " / " + t.cells.length),
          node("small", detail),
        );
        $("laneTotals").append(b);
      }
      put(
        "transferDetails",
        "One trial per column on each line. Use the original healthy " +
          (isLink ? "sample" : "scan") +
          " for alignment." +
          (isLink
            ? " The third trial blocks new samples from just after release until one scan must see stale data. Width varies."
            : third
              ? " The third trial preserves the elapsed time across inhibited scans, rounded up to whole scan periods."
              : "") +
          " An em dash means the control or trigger is unavailable. Times are in ms.",
      );
      const header = ["Law", "Scan / bus", "Offset", "Fixed", "New start", "Aligned"];
      if (third) header.push("Width", name);
      table(
        $("transferTable"),
        header,
        t.cells.map((c) => [
          c.mismatch ? "Alternate" : "Nominal",
          c.scan + " / " + c.bus,
          c.offset,
          hit(c.clock),
          c.at ?? "—",
          hit(c.aligned),
          ...(third ? [c.span ?? "—", hit(c.expired)] : []),
        ]),
        "Original controller on changed clocks",
      );
      $("saveParts").append(action("Timing results", () => save(tag + "-clocks.json", json(t))));
    }
    const grades = CellTrial.gradeContext(doc);
    const pattern = grades.supports[0];
    const pins = [...pattern].flatMap((x, i) =>
      x === "*" ? [] : ["ticket #" + (i + 1) + " is " + (x === "G" ? "good" : "reject")],
    );
    const condition = !pins.length
      ? "Every order of this length reproduced the error."
      : (grades.exact ? "The error appeared exactly when " : "One sufficient combination is when ") +
        pins.join(" and ") +
        ".";
    put(
      "gradeOutcome",
      condition +
        " " +
        grades.matches +
        " / " +
        grades.rows.length +
        " orders reproduced this credit at the same time.",
    );
    put(
      "gradeContrast",
      (grades.nearest ? "Compare " + doc.job.lot + " with " + grades.nearest + ", which passed. " : "") +
        "Release, eligible receipt and return times must match the corresponding healthy and disturbed runs. " +
        grades.other +
        " orders were inconclusive.",
    );
    put(
      "gradePatterns",
      "Smallest patterns covering this failure · " +
        grades.supports.join(" or ") +
        ". An asterisk allows either grade. The comparison holds the recorded clocks and pulse fixed.",
    );
    function compareOrder(lot) {
      comparison = lot ? CellTrial.check(doc.source, doc.mapping, { ...doc.job, lot }).trace : null;
      seek(i);
      $("compareCredit").scrollIntoView?.({ block: "center" });
    }
    const clearOrder = action("Remove comparison", () => {
      compareOrder(null);
      clearOrder.hidden = true;
    });
    clearOrder.hidden = true;
    clearOrder.id = "clearOrder";
    const compare = (label, lot) =>
      action(label, () => {
        compareOrder(lot);
        clearOrder.hidden = false;
      });
    if (grades.nearest) {
      const b = compare("Compare passing order " + grades.nearest, grades.nearest);
      b.id = "passingOrder";
      $("gradeActions").append(b);
    }
    $("gradeActions").append(clearOrder);
    const outcomes = {
      same: "Same wrong credit",
      pass: "Passed",
      control: "Control failed",
      shifted: "Timing shifted",
      other: "Other failure",
      unavailable: "Could not execute",
    };
    table(
      $("gradeRows"),
      ["Order", "Credited ID", "Result"],
      grades.rows.map((r) => [
        r.lot === doc.job.lot || !["pass", "same"].includes(r.outcome) ? r.lot : compare(r.lot, r.lot),
        r.credited ?? "—",
        outcomes[r.outcome],
      ]),
      "All grade orders at the recorded timing",
    );
    $("saveParts").append(action("Grade comparison", () => save(tag + "-grades.json", json(grades))));
    function status(s, kind = "") {
      $("editStatus").hidden = false;
      $("editStatus").className = "cpResult " + kind;
      put("editStatus", s);
    }
    put(
      "testScope",
      "Replay the original " +
        original.rows.length +
        " inputs and rerun the cell. Check the timing panel, then every order of one to six pieces with and without a final interruption under both plant laws. Cross every grade order with the initial and reduced timing. Sweep both pauses and link gaps on every order of the reduced length. A stopped line fails.",
    );
    function clearVerdict() {
      approved = null;
      seek(chosen);
      $("testDetails").hidden = true;
      $("editActions").replaceChildren();
      $("orderMap").replaceChildren();
      $("orderMap").hidden = true;
      $("returnPanel").hidden = true;
      $("returnPanel").replaceChildren();
    }
    function finish(source, r, label) {
      const failed =
        r.tests.find((v) => !v.passed) ||
        r.orders?.first ||
        r.grades?.first ||
        Object.values(r.windows || {}).find((g) => g.first)?.first ||
        r.crossed?.first;
      const tail = failed
        ? " First failure on " +
          failed.job.lot +
          " with a " +
          time(failed.job.scan) +
          " scan. " +
          (failed.rules ||
            (failed.edit === "wrong" ? "Wrong ticket" : failed.edit) ||
            "Credit history") +
          "."
        : "";
      const msg =
        (r.accepted ? "Passed · " : "Rejected · ") +
        label +
        " · " +
        r.passed +
        " / " +
        r.total +
        " timing tests. " +
        (r.orders ? r.orders.passed + " / " + r.orders.total + " order checks. " : "") +
        (r.grades ? r.grades.passed + " / " + r.grades.total + " grade and timing combinations. " : "") +
        Object.values(r.windows || {})
          .map((g) => g.passed + " / " + g.total + (g.kind === "pause" ? " pauses. " : " link gaps. "))
          .join("") +
        (r.crossed
          ? r.crossed.checked.toLocaleString("en-US") + " placements checked on other orders. "
          : "") +
        (r.motion
          ? "Motion and recorded inputs match. "
          : "The recorded motion, phase or inputs changed. ") +
        (r.changed.length
          ? "First changed output at " + time(r.changed[0]) + "."
          : "All outputs are unchanged.") +
        tail;
      if (r.windows) maps(doc, source, r, label, save, options.standalone);
      status(msg, r.accepted ? "ok" : "bad");
      if (r.accepted) {
        approved = CellTrial.check(source, doc.mapping, doc.job).trace;
        seek(i);
      }
      $("editActions").append(
        action("Save tested ST", () => write("my-fix.st", source)),
        action("Save verdict", () => save(tag + "-verdict.json", json(r))),
      );
      $("testDetails").hidden = false;
      table(
        $("editRows"),
        ["Order", "Law", "Scan / bus", "Fault · start + duration", "Home / limit", "Rules"],
        r.tests
          .concat(r.orders?.tests || [], r.grades?.tests || [])
          .map((v) => [
            v.job.lot,
            v.job.mismatch ? "Alternate" : "Nominal",
            v.job.scan + " / " + v.job.bus,
            v.job.faults.map((f) => f.kind + " · " + f.at + " + " + f.span).join(", ") || "Control",
            (v.home_ms ?? "—") + " / " + v.limit_ms,
            v.passed ? "Pass" : v.rules || "Ledger",
          ]),
        "Job results in milliseconds",
      );
    }
    async function check(value, label) {
      const epoch = ++editing;
      clearVerdict();
      status("Replaying the controller and checking the full job…");
      try {
        const src = typeof value === "string" ? value : await CellTrial.input(value);
        await wait();
        if (epoch !== editing || !canvas.isConnected) return;
        const stop = action("Cancel check", () => {
          editing++;
          clearVerdict();
          status("Check cancelled. This edit has no verdict.");
        });
        stop.id = "cancelEdit";
        $("editActions").replaceChildren(stop);
        const live = () => epoch === editing && canvas.isConnected;
        const r = await CellTrial.interactive(CellTrial.verification(doc, src), async (progress) => {
          if (!live()) throw Error("Cancelled.");
          status(checking(progress));
          await wait();
          if (!live()) throw Error("Cancelled.");
        });
        if (!live()) return;
        $("editActions").replaceChildren();
        finish(src, r, label);
        return r;
      } catch (err) {
        if (epoch === editing && canvas.isConnected) {
          clearVerdict();
          status("Cannot test this edit. " + err.message, "bad");
        }
      }
    }
    $("chooseEdit").onclick = () => $("editedFile").click();
    $("editedFile").onchange = async (ev) => {
      const file = ev.target.files[0];
      ev.target.value = "";
      if (file) await check(file, file.name);
    };
    $("pasteEdit").onclick = () => {
      if (!$("candidateST").value) $("candidateST").value = doc.source;
      $("copyEditor").hidden = false;
      $("candidateST").focus();
    };
    $("closeEdit").onclick = () => {
      $("copyEditor").hidden = true;
    };
    $("runEdit").onclick = () => check($("candidateST").value, "Working copy");
    $("candidateST").oninput = () => {
      editing++;
      clearVerdict();
      status("This working copy has untested changes.");
    };
    function display(proposal) {
      if (proposal?.candidate) {
        const r = proposal.verdict;
        put(
          "proposalText",
          "Line " +
            proposal.line +
            " · Replace the expression with the mapped receipt. This candidate passed " +
            r.passed +
            " / " +
            r.total +
            " local trials and all " +
            r.orders.total +
            " order checks, plus " +
            r.grades.total +
            " grade and timing combinations and " +
            (r.windows.link.total + r.windows.pause.total + r.crossed.checked).toLocaleString("en-US") +
            " return placements. It preserved the recorded movement. Review the edit before using it.",
        );
        if (!editing) maps(doc, proposal.candidate, r, "Proposed edit", save, options.standalone);
        $("proposalDiff").hidden = false;
        put("proposalDiff", proposal.patch);
        $("candidateActions").append(
          action("Compare on trace", () => {
            editing++;
            clearVerdict();
            finish(proposal.candidate, r, "Proposed edit");
            return r;
          }),
          action("Download patch", () => write(tag + ".patch", proposal.patch)),
          action("Proposed ST", () => write("proposed.st", proposal.candidate)),
        );
      } else put("proposalText", proposal?.reason || "No edit available for this trace.");
    }
    renderTransfer(CellTrial.transfer(CellAdapter.setup(doc.source, doc.mapping), doc));
    let cancelled = false;
    const ready = (async () => {
      try {
        if (!why) throw Error(options.traceError || "Source trace unavailable.");
        put("proposalText", "Testing a candidate against the recorded inputs…");
        await wait();
        const live = () => !cancelled && canvas.isConnected;
        if (!live()) return;
        const proposal = await CellTrial.interactive(
          CellCauses.suggestions(doc, why),
          async (progress) => {
            if (!live()) throw Error("Cancelled.");
            put("proposalText", checking(progress));
            await wait();
            if (!live()) throw Error("Cancelled.");
          },
        );
        if (live()) display(proposal);
      } catch (error) {
        if (!cancelled && canvas.isConnected)
          display({ reason: "No verified proposal. " + error.message });
      }
    })();
    return {
      check,
      save: saveHtml,
      ready,
      cancel: () => {
        cancelled = true;
        if (canvas.isConnected)
          put("proposalText", "Proposal check cancelled. The original regression is available.");
      },
    };
  }
  function review(e, doc, save, standalone = false) {
    let why, traceError;
    try {
      why = CellCauses.explain(doc);
    } catch (error) {
      traceError = error.message;
    }
    return render(e, doc, save, { standalone, why, traceError });
  }
  globalThis.CellReceipt = Object.freeze({ review, node, action, table, wait, put });
})();
