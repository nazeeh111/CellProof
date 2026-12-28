/* Compare completed reports, including repeated reads of the same image. */
(() => {
  "use strict";
  const data = CellData.camera;
  const $ = (id) => document.getElementById(id);
  const titles = {
    immediate: "Original",
    two: "Two scans",
    short: "49 ms wait",
    timed: "Timed check",
    uniform: "Fixed 13 periods",
  };
  const conditions = {
    pulse: "1 ms wrong verdict",
    burst: "8 ms wrong verdict",
    held: "8 ms error + lost frames",
    drop: "Lost frames only",
    clean: "No extra fault",
    persistent: "Persistent wrong verdict",
  };
  const ms = (n) => (n === null ? "—" : n.toLocaleString("en-US") + " ms");
  const same = (a, b) =>
    a === b ||
    (a &&
      b &&
      typeof a === "object" &&
      typeof b === "object" &&
      Array.isArray(a) === Array.isArray(b) &&
      Object.keys(a).length === Object.keys(b).length &&
      Object.keys(a).every((k) => Object.hasOwn(b, k) && same(a[k], b[k])));
  function selectCase(design, line, condition) {
    if (
      !Object.hasOwn(data.programs, design) ||
      !Number.isInteger(line) ||
      line < -2 ||
      line >= data.lines.length ||
      !Object.hasOwn(conditions, condition)
    )
      throw Error("Unknown comparison");
    const base =
      line < 0
        ? {
            ...CellData.defaults,
            lot: "R",
            scan: line === -1 ? 5 : 7,
            bus: line === -1 ? 20 : 7,
            rx: 0,
            tx: line === -1 ? 1 : 0,
          }
        : data.lines[line];
    const initial = CellSim.camera(data.programs[design].variants[0], base, 0, 0);
    const first = initial.rows.find(
      (r) => r[10] && r[11] && r[12] && r[13] && !r[14] && r[15] && !r[20] && r[22] === 1,
    );
    if (!first) throw Error("No eligible measurement");
    const stamp = first[0] - first[1];
    const lost = condition === "held" || condition === "drop";
    const scenario = lost
      ? { ...base, faults: [...base.faults, { kind: "link", at: stamp + 8, span: 61 }] }
      : base;
    const at = condition === "persistent" ? 0 : stamp;
    const width = {
      clean: 0,
      drop: 0,
      pulse: 1,
      burst: 8,
      held: 8,
      persistent: base.lot.length * 1500 + 450,
    }[condition];
    const choices = { immediate: 0, two: 1 };
    if (line === -2) choices.short = 7;
    choices.timed = Math.ceil(50 / base.scan);
    choices.uniform = 13;
    return { scenario, at, width, stamp, choices };
  }
  function record(trace, wait) {
    const commands = [];
    for (const r of trace.rows) {
      const prev = commands.at(-1);
      if (!prev || r.slice(24).some((x, i) => x !== prev[i + 1])) commands.push([r[0], ...r.slice(24)]);
    }
    const report = CellSim.review(trace),
      last = trace.rows.at(-1);
    return {
      wait,
      commands,
      failures: report.failures,
      home: report.home,
      limit: report.limit,
      physical: [last[7], last[8]],
      booked: [last[29], last[30]],
      picked: trace.rows.find((r) => r[26])?.[0] ?? null,
      grip: trace.events.find((e) => e[1] === "grip")?.[0] ?? null,
      wrong: trace.events.filter((e) => e[1] === "misroute").length,
    };
  }
  function compare({ design, line, condition }) {
    const { scenario, at, width, stamp, choices } = selectCase(design, line, condition);
    const runs = {},
      traces = {};
    for (const [name, wait] of Object.entries(choices)) {
      const trace = CellSim.camera(data.programs[design].variants[wait], scenario, at, width);
      runs[name] = record(trace, wait);
      traces[name] = trace;
    }
    const doc = { format: "cellproof.camera.v1", design, line, condition, scenario, at, width, runs };
    return { doc, traces, stamp };
  }
  function restore(doc) {
    const fresh = compare(doc);
    if (!same(doc, fresh.doc)) throw Error("Comparison does not match the compiled programs");
    return fresh.doc;
  }
  function alternative(result, rule) {
    const { doc, traces } = result;
    const actual = traces[rule],
      c = doc.scenario;
    const lot = Array.from(c.lot, (grade, i) =>
      i && doc.condition !== "persistent" ? grade : grade === "R" ? "G" : "R",
    ).join("");
    const other = CellSim.camera(
      data.programs[doc.design].variants[doc.runs[rule].wait],
      { ...c, lot },
      0,
      0,
    );
    const delta = actual.rows.find((r, i) => r.slice(10).some((x, j) => x !== other.rows[i][j + 10]));
    return {
      first: delta?.[0] ?? null,
      lot,
      scans: actual.rows.length,
    };
  }
  function images(trace) {
    const list = [];
    for (const r of trace.rows) {
      if (r[10] && r[11] && r[12] && r[13] && r[15] && !r[20] && r[22] === 1) {
        const sample = r[0] - r[1];
        if (list.at(-1)?.sample !== sample) list.push({ sample, verdict: r[16] ? "R" : "G", scans: [] });
        list.at(-1).scans.push(r[0]);
      }
      if (r[26]) break;
    }
    return list;
  }
  function options(object) {
    return Object.entries(object)
      .map(([key, text]) => '<option value="' + key + '">' + text + "</option>")
      .join("");
  }
  function mount(design, download) {
    const lines = data.lines
      .map(
        (c, i) =>
          '<option value="' +
          i +
          '">' +
          c.scan +
          " ms · " +
          c.speed +
          " mm/s · " +
          (c.mismatch ? "alternate" : "nominal") +
          "</option>",
      )
      .join("");
    const el = $("cameraLab");
    el.innerHTML =
      '<section class="panel inner cuePanel"><div class="cueHeader"><div><h2>Can two scans confirm one camera report?</h2>' +
      '<p class="note">Follow the first piece. The simulated camera completes its inspection, but the reported grade can be wrong.</p></div>' +
      '<button id="camReset">Reset example</button></div>' +
      '<div class="cueActions"><label>Receipt design<select id="camDesign"><option value="restart">Retained receipt</option><option value="edge">Edge detection</option></select></label>' +
      '<label>Work order<select id="camLine"><option value="-1">One reject · 5 ms</option><option value="-2">Age limit · 7 ms</option>' +
      '<optgroup label="Three pieces with interruption">' +
      lines +
      "</optgroup></select></label>" +
      '<label>Camera condition<select id="camCase">' +
      options(conditions) +
      "</select></label></div>" +
      '<p class="cameraSetup" id="camSetup"></p>' +
      '<div class="cameraScroll" tabindex="0" aria-label="Controller comparison"><table aria-label="Inspection outcomes"><thead><tr>' +
      "<th>Choose a controller</th><th>Minimum wait</th><th>First request</th><th>Home</th><th>Good / reject</th><th>Local check</th></tr></thead>" +
      '<tbody id="camRows"></tbody></table></div>' +
      '<p class="note" id="camLimit"></p></section>' +
      '<section class="panel inner cuePanel"><div class="cueHeader"><div><h2 id="camTitle"></h2>' +
      '<p id="camSummary" class="note"></p></div><strong id="camImages"></strong></div>' +
      '<div class="cameraFrames" id="camFrames"></div>' +
      '<div class="cameraProof"><b id="camTruth"></b><p id="camDifference" aria-live="polite"></p></div>' +
      '<p id="camAudit" class="note"></p></section>' +
      '<section class="panel inner"><h2>What the waiting period buys</h2>' +
      "<p>With one wrong interval up to 8 ms and image age at most 42 ms, the first and last wrong readings can be 49 ms apart. The timed check waits at least 50 ms for matching reports on the same ticket. Switching task periods changes the number of scans it needs.</p>" +
      "<p>Try the age limit case or a persistent wrong verdict. A persistent error can hide the true grade from every controller in this comparison. The checker still knows the work order.</p>" +
      '<div class="cameraTools"><button id="camSave" class="primary">Save comparison</button><button id="camPatch">Timed ST patch</button>' +
      '<a class="button" href="../output/inspection-projects.zip" download>5 ms IEC projects</a></div>' +
      '<p class="note">The patch assumes the selected task period. Verify the export independently from a trusted checkout.</p>' +
      '<code class="cameraCommand" id="camCommand"></code><p class="note" id="camExtract"></p></section>';
    let result, active;
    function choose(rule) {
      active = rule;
      const { traces, doc } = result;
      const observations = images(traces[rule]),
        compareTo = alternative(result, rule);
      const n = observations.reduce((sum, img) => sum + img.scans.length, 0);
      const expected = doc.scenario.lot[0];
      const visible = doc.runs[rule];
      const canReduce = Boolean(
        doc.line >= 0 && visible.failures && !doc.runs.timed.failures && doc.condition !== "persistent",
      );
      $("camCommand").textContent =
        "python3 -m checks.camera_record cellproof-camera.json" + (canReduce ? " --witness " + rule : "");
      $("camExtract").textContent = canReduce
        ? "The command also exports a reduced failure and a patch for this selected controller."
        : doc.runs.timed.failures
          ? "The timed edit fails this comparison. No correction is offered."
          : "For a reduced case, select a failing controller on a three-piece line.";
      for (const b of el.querySelectorAll("[data-camera]"))
        b.setAttribute("aria-pressed", String(b.dataset.camera === rule));
      $("camTitle").textContent = titles[rule] + " · Evidence before pickup";
      $("camSummary").textContent =
        "Each block is one image. Times below the report are the PLC scans that read it.";
      $("camImages").textContent =
        n +
        " eligible scan" +
        (n === 1 ? "" : "s") +
        " · " +
        observations.length +
        " distinct image" +
        (observations.length === 1 ? "" : "s");
      $("camFrames").innerHTML = observations
        .map(
          (frame) =>
            '<div class="cameraFrame ' +
            (frame.verdict === expected ? "right" : "wrong") +
            '">' +
            "<small>Sample " +
            ms(frame.sample) +
            "</small><strong>" +
            (frame.verdict === "R" ? "Reject" : "Good") +
            (frame.verdict === expected ? " · correct" : " · wrong") +
            "</strong>" +
            "<span>" +
            frame.scans.map(ms).join(", ") +
            "</span></div>",
        )
        .join("");
      $("camTruth").textContent = "Ticket 1 should be " + (expected === "R" ? "rejected." : "accepted.");
      $("camDifference").textContent =
        compareTo.first === null
          ? "All " +
            compareTo.scans +
            " PLC input and output records also fit order " +
            compareTo.lot +
            " with an accurate camera. The two jobs look identical to this controller."
          : "Change the order to " +
            compareTo.lot +
            " and give it an accurate report. The first difference in the controller history appears at " +
            ms(compareTo.first) +
            ".";
      $("camAudit").textContent =
        "First grip " +
        ms(visible.grip) +
        " · Final PLC counts " +
        visible.booked.join(" / ") +
        " · Violated requirements " +
        (visible.failures || "none") +
        "." +
        (visible.wrong && visible.physical.every((v, i) => visible.booked[i] === v)
          ? " The counters match the actual trays. The work order called for a different route."
          : "");
    }
    function run() {
      result = compare({
        design: $("camDesign").value,
        line: Number($("camLine").value),
        condition: $("camCase").value,
      });
      const { doc, stamp } = result,
        c = doc.scenario;
      $("camSetup").textContent =
        "Order " +
        c.lot +
        " · Scan " +
        ms(c.scan) +
        " · Bus " +
        ms(c.bus) +
        " · First eligible stationary sample " +
        ms(stamp) +
        (c.faults.some((f) => f.kind === "pause") ? " · Pause at 1,123 ms" : "");
      const pass = !doc.runs.timed.failures;
      $("camPatch").disabled = !pass;
      $("camPatch").textContent = pass ? "Original to timed patch" : "No passing timed edit";
      $("camRows").innerHTML = Object.entries(doc.runs)
        .map(
          ([key, d]) =>
            '<tr><td><button data-camera="' +
            key +
            '">' +
            titles[key] +
            "</button></td><td>" +
            ms(d.wait * c.scan) +
            "</td><td>" +
            ms(d.picked) +
            "</td><td>" +
            ms(d.home) +
            "</td><td>" +
            d.physical.join(" / ") +
            '</td><td class="' +
            (d.failures ? "bad" : "ok") +
            '">' +
            (d.wrong
              ? "Wrong tray"
              : d.home !== null && d.home > d.limit
                ? "Late"
                : d.failures
                  ? "Failed"
                  : "Pass") +
            "</td></tr>",
        )
        .join("");
      $("camLimit").textContent =
        "Physical tray counts · Required return by " +
        ms(doc.runs.immediate.limit) +
        ". G means good and R means reject. The camera error gives no extra time.";
      for (const b of el.querySelectorAll("[data-camera]")) b.onclick = () => choose(b.dataset.camera);
      choose(doc.runs[active] ? active : "two");
    }
    function select(input) {
      $("camDesign").value = input.design;
      $("camLine").value = String(input.line);
      $("camCase").value = input.condition;
      active = input.line === -2 ? "short" : "two";
      run();
    }
    $("camLine").onchange = () => {
      if ($("camLine").value === "-2") {
        $("camCase").value = "held";
        active = "short";
      }
      run();
    };
    $("camDesign").onchange = run;
    $("camCase").onchange = run;
    const reset = () => select({ design, line: -1, condition: "pulse" });
    $("camReset").onclick = reset;
    const save = () => download("cellproof-camera.json", JSON.stringify(result.doc, null, 2));
    $("camSave").onclick = save;
    $("camPatch").onclick = () => {
      const { doc } = result;
      if (doc.runs.timed.failures) return;
      download(
        "camera-" + doc.design + "-" + doc.scenario.scan + "ms.patch",
        data.programs[doc.design].patches[doc.runs.timed.wait],
        "text/plain",
      );
    };
    reset();
    return { save, select };
  }
  globalThis.CellCamera = { compare, alternative, images, restore, mount };
})();
