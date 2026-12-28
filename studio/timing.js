/* State-triggered disturbance replay over the isolated compiled twin. */
(() => {
  "use strict";
  const modes = ["clock", "ticket", "milestone"];
  const names = { clock: "Fixed time", ticket: "Ticket arrival", milestone: "Sensor milestone" };
  const signals = {
    ticket: "visible",
    moving: "moving",
    seated: "seated",
    stopped: "stopped at nest",
    inspected: "inspected",
    busy: "in transfer",
    receipt: "receipt visible",
  };
  const namesShort = {
    both: "Both",
    milestone: "Milestone only",
    clock: "Fixed only",
    neither: "Neither",
    control: "Already fails",
  };
  const symbols = { both: "B", milestone: "M", clock: "F", neither: "", control: "!" };
  const speeds = Array.from({ length: 9 }, (_, i) => 1400 - 100 * i);
  const cycles = Array.from({ length: 13 }, (_, i) => 240 + 30 * i);
  const milli = (v) => (v === null ? "—" : v.toLocaleString("en-US") + " ms");
  const $ = (id) => document.getElementById(id);
  const addFault = (base, rule, at) =>
    at === null ? base : { ...base, faults: [...base.faults, { kind: rule.kind, at, span: rule.span }] };
  function prepare(item, source) {
    const original = CellSim.replay(item.variants[0], source);
    const signature = CellSim.probe(item.variants[0], source).code;
    if (!signature || source.faults.length !== 1)
      throw new RangeError("Start from one disturbance with an alert.");
    const rules = Object.fromEntries(modes.map((m) => [m, CellSim.learn(original, m)]));
    return { item, source, signature, rules };
  }
  function compare(plan, target, policies = modes) {
    const { item, source, signature, rules } = plan;
    const [before, after] = item.variants;
    const control = CellSim.probe(before, target);
    const ledger = item.project === "restart" || item.project === "edge";
    const result = {
      format: "cellproof.replay.v1",
      project: item.project,
      source,
      target,
      signature,
      control: control.code,
      control_failures: control.audit.failures,
      runs: {},
    };
    const cache = new Map();
    for (const policy of policies) {
      const rule = rules[policy];
      const key = JSON.stringify(rule);
      if (!cache.has(key)) {
        const a = CellSim.probe(before, target, rule, ledger),
          b = CellSim.probe(after, target, rule, ledger);
        const edited =
          b.onset === a.onset ? b : CellSim.probe(after, addFault(target, rule, a.onset), null, ledger);
        cache.set(key, {
          rule,
          observed: a.observed,
          onset: a.onset,
          edited_onset: b.onset,
          original: a.code,
          original_failures: a.audit.failures,
          edited_failures: edited.audit.failures,
          ledger_history: ledger
            ? a.history.length === edited.history.length &&
              a.history.every((value, k) => value === edited.history[k])
            : null,
          edited: edited.code,
        });
      }
      result.runs[policy] = cache.get(key);
    }
    return result;
  }
  function state(doc, mode) {
    const r = doc.runs[mode];
    if (doc.control_failures) return "Already fails";
    if (r.onset === null) return r.observed === null ? "Signal absent" : "Too late";
    if (!r.original_failures) return "No violation";
    if (r.original !== doc.signature) return "Other alert";
    if (r.edited_failures) return "Edit fails";
    if (r.ledger_history === false) return "Motion changed";
    if (r.edited_onset !== r.onset) return "Trigger changed";
    return "Repeated";
  }
  function category(doc) {
    if (doc.control_failures) return "control";
    const clock = state(doc, "clock") === "Repeated",
      sensor = state(doc, "milestone") === "Repeated";
    return clock ? (sensor ? "both" : "clock") : sensor ? "milestone" : "neither";
  }
  function describe(rule) {
    return rule.milestone === "clock"
      ? "From job start"
      : "Ticket " + rule.ticket + " " + signals[rule.milestone];
  }
  function detail(doc, key) {
    const row = doc.runs[key],
      rule = row.rule;
    const status = state(doc, key);
    const when =
      rule.milestone === "clock"
        ? "At " + milli(rule.delay)
        : describe(rule) + " · " + milli(rule.delay) + " later";
    const left = row.observed === null ? 0 : (100 * row.observed) / doc.scale;
    const start = row.onset === null ? left : (100 * row.onset) / doc.scale;
    const width = (100 * rule.span) / doc.scale;
    return (
      '<div class="cueTrack"><div class="cueName"><strong>' +
      names[key] +
      "</strong><small>" +
      when +
      '</small></div><div class="cueLane" aria-hidden="true">' +
      (row.observed === null || rule.milestone === "clock"
        ? ""
        : '<span class="sensed" style="left:' + left + "%;width:" + (start - left) + '%"></span>') +
      (row.onset === null
        ? ""
        : '<span class="pulse" style="left:' + start + "%;width:" + width + '%"></span>') +
      '</div><button data-run-rule="' +
      key +
      '" class="cueResult ' +
      (status === "Repeated" ? "match" : "") +
      '" ' +
      (row.onset === null ? "disabled" : "") +
      ' aria-label="Open ' +
      names[key] +
      " replay at " +
      milli(row.onset) +
      ", " +
      status +
      '"><strong>' +
      milli(row.onset) +
      "</strong><small>" +
      status +
      (row.onset === null ? "" : " ↗") +
      "</small></button></div>"
    );
  }
  function fromStudy(item, index) {
    const [seed, kind, at, span, outcome] = CellData.comparisons.cases[item.project][index];
    const [source, target] = CellData.comparisons.profiles[seed];
    const plan = prepare(item, { ...source, faults: [{ kind, at, span }] });
    const result = compare(plan, target);
    if (category(result) !== outcome) throw new Error("Saved timing classification differs");
    return { plan, target };
  }
  // JSON is input data only. Recompute all predictions before showing a saved result.
  function restore(item, doc) {
    const same = (a, b) => {
      if (a === b) return true;
      if (!a || !b || typeof a !== "object" || typeof b !== "object" || Array.isArray(a) !== Array.isArray(b))
        return false;
      return (
        Object.keys(a).length === Object.keys(b).length &&
        Object.keys(a).every((k) => Object.hasOwn(b, k) && same(a[k], b[k]))
      );
    };
    if (
      doc.project !== item.project ||
      doc.target.lot !== doc.source.lot ||
      doc.target.faults.length > 1 ||
      doc.target.faults.some((f) => f.kind !== "pause" || f.at !== 0 || f.span > 1000)
    )
      throw new Error("Wrong comparison");
    for (const c of [doc.source, doc.target]) {
      if (
        !same(Object.keys(c).sort(), Object.keys(CellData.defaults).sort()) ||
        c.faults.some((f) => Object.keys(f).sort().join() !== "at,kind,span")
      )
        throw new Error("Wrong fields");
    }
    const plan = prepare(item, doc.source);
    if (!same(compare(plan, doc.target), doc)) throw new Error("Recomputed comparison differs");
    return { plan, target: doc.target };
  }
  function mount(item, call, download, getSource) {
    const pane = $("timingLab");
    let active = true;
    const records = CellData.comparisons.cases[item.project] || [];
    const groups = ["clock", "milestone", "control", "both", "neither"]
      .map((k) => {
        const options = records
          .map(([s, kind, at, span, tag], i) =>
            tag === k
              ? '<option value="' +
                i +
                '">' +
                s +
                " · " +
                kind +
                " at " +
                at +
                " ms · " +
                span +
                " ms</option>"
              : "",
          )
          .join("");
        return options ? '<optgroup label="' + namesShort[k] + '">' + options + "</optgroup>" : "";
      })
      .join("");
    let plan = prepare(item, structuredClone(item.case));
    let current = null,
      serial = 0;
    let target = { ...plan.source, faults: [], mismatch: 1 };
    pane.innerHTML =
      '<section class="panel inner cuePanel"><div class="cueHeader"><div><h2>Can the same fault follow a workpiece?</h2>' +
      '<p class="note" id="cueSource"></p></div><button id="useRun">Use current replay</button></div>' +
      '<div class="caseStrip"><label for="studyCase">Source case</label><select id="studyCase">' +
      '<option value="-1">Library example</option>' +
      groups +
      '<option value="-2" disabled>Custom source</option></select><span id="studyStatus"></span></div>' +
      '<div class="cueActions"><label>Target model<select id="cuePlant"><option value="1">Alternate dynamics</option>' +
      '<option value="0">Nominal dynamics</option></select></label>' +
      '<label>Scan period (ms)<input id="cueScan" type="number" min="4" max="25" step="1" /></label>' +
      '<label>Startup pause (ms)<input id="cueStartup" type="number" min="0" max="1000" step="1" /></label>' +
      '<button id="updateLab" class="primary">Run comparison</button></div>' +
      '<p id="labError" class="formError" role="alert" hidden></p>' +
      '<div class="cueBars" id="cueBars"></div><div class="cueFoot"><span><i class="cueDot"></i>Observed signal</span>' +
      '<span><i class="cuePulse"></i>Applied fault</span><span>Choose a time to open its replay.</span></div></section>' +
      '<section class="panel inner surface"><div class="cueHeader"><div><h2>Operating range</h2>' +
      '<p class="note">Change the belt speed and transfer duration together. Each square runs a separate virtual job.</p></div>' +
      '<strong id="gridStatus" role="status"></strong></div>' +
      '<div class="cueSplit"><div><div class="fieldAxis">Belt speed · mm/s</div><div class="fieldScroll" tabindex="0" aria-label="Timing comparisons">' +
      '<div id="field" class="cueField"></div></div><div class="horizontalAxis">Robot service time · ms</div>' +
      '<div class="cueLegend" id="cueLegend"></div></div>' +
      '<div class="readout"><h3>Selected line</h3><p id="lineSettings"></p><p id="lineResult" aria-live="polite"></p>' +
      '<p class="note">Repeated means the original failed the local requirements with the same alert and the edit passed at the same onset. Save the comparison for independent verification.</p>' +
      '<div class="pathCheck" id="pathCheck"><b id="pathStatus"></b><span id="pathPeak"></span><button id="matchSpeed" hidden></button></div>' +
      '<button id="saveLab">Save comparison</button><p class="note">Verify the download from the repository with</p>' +
      '<code id="cueCommand"></code></div></div></section>';
    const err = (text = "") => {
      $("labError").hidden = !text;
      $("labError").textContent = text;
    };
    function sync() {
      $("cuePlant").value = String(target.mismatch);
      $("cueScan").value = String(target.scan);
      $("cueStartup").value = String(target.faults[0]?.span || 0);
    }
    function highlight() {
      for (const b of pane.querySelectorAll("[data-grid-speed]")) {
        const selected = +b.dataset.gridSpeed === target.speed && +b.dataset.gridCycle === target.cycle;
        b.setAttribute("aria-pressed", String(selected));
      }
    }
    function refresh() {
      const chosen = Number($("studyCase").value);
      const archived = chosen >= 0 && CellData.comparisons.profiles[records[chosen][0]][1];
      const sameTarget =
        archived &&
        Object.keys(archived).every((k) =>
          k === "faults" ? target.faults.length === 0 : target[k] === archived[k],
        );
      $("studyStatus").textContent = archived
        ? sameTarget
          ? "Retuned study line"
          : "Edited target line"
        : records.length
          ? records.length + " study cases available"
          : "Separate controller study";
      current = compare(plan, target);
      const origin = plan.source.faults[0];
      $("cueSource").textContent =
        "Source lot " +
        plan.source.lot +
        " · " +
        origin.kind +
        " at " +
        milli(origin.at) +
        " for " +
        milli(origin.span) +
        ". Only earlier PLC inputs select the trigger.";
      const max =
        Math.max(origin.at, ...modes.map((k) => current.runs[k].onset ?? current.runs[k].observed ?? 0)) +
        origin.span;
      const scale = Math.max(250, Math.ceil((max + 40) / 250) * 250);
      $("cueBars").innerHTML =
        modes.map((k) => detail({ ...current, scale }, k)).join("") +
        '<div class="cueTicks"><span>0</span><span>' +
        milli(scale / 2) +
        "</span><span>" +
        milli(scale) +
        "</span></div>";
      for (const btn of pane.querySelectorAll("[data-run-rule]")) {
        btn.onclick = () => {
          const r = current.runs[btn.dataset.runRule];
          if (r.onset !== null) call(addFault(target, r.rule, r.onset));
        };
      }
      $("lineSettings").textContent =
        target.speed + " mm/s belt · " + milli(target.cycle) + " service · " + milli(target.scan) + " scans";
      const path = CellSim.pathLimits(target);
      $("pathCheck").classList.toggle("over", path.over);
      $("pathStatus").textContent = path.over
        ? "Planned motion exceeds the slide limit"
        : "Planned motion within speed limits";
      $("pathPeak").textContent =
        "Peak return " +
        path.y.toFixed(3) +
        " m/s · Slide limit " +
        CellData.axes.y_travel.limit_m_s +
        " m/s. The controller verdict is separate.";
      $("matchSpeed").hidden = !path.over;
      $("matchSpeed").textContent = "Try " + path.minimum + " ms service";
      $("matchSpeed").onclick = () => {
        target = { ...target, cycle: path.minimum };
        sync();
        err();
        refresh();
      };
      const best = current.runs.milestone;
      const result = category(current);
      const note = {
        both: "Both the clock and the milestone repeat the alert.",
        milestone: "The milestone repeats the alert. Fixed time misses it.",
        clock: "Only fixed time repeats the alert in this pair.",
        control: "The target has an alert before the selected fault is added.",
        neither: "Neither fixed time nor the milestone repeats the alert.",
      }[result];
      $("lineResult").textContent =
        note +
        (best.rule.milestone === "clock"
          ? " No earlier signal was available, so the rule uses the clock."
          : best.observed === null
            ? " The expected signal never appears."
            : " " + describe(best.rule) + " at " + milli(best.observed) + ".");
      $("cueCommand").textContent = "python3 -m checks.lab cellproof-" + item.project + "-timing.json";
      highlight();
    }
    function field() {
      const token = ++serial,
        el = $("field");
      el.innerHTML = "";
      const tally = { both: 0, milestone: 0, clock: 0, neither: 0, control: 0 };
      $("cueLegend").innerHTML = "";
      $("gridStatus").textContent = "Computing…";
      const base = target;
      let n = 0;
      function row() {
        if (!active || serial !== token) return;
        const speed = speeds[n];
        const label = document.createElement("span");
        label.textContent = speed;
        el.append(label);
        for (const cycle of cycles) {
          const c = { ...base, speed, cycle };
          const kind = category(compare(plan, c, ["clock", "milestone"]));
          tally[kind]++;
          const b = document.createElement("button");
          b.dataset.gridSpeed = speed;
          b.dataset.gridCycle = cycle;
          const exceeds = CellSim.pathLimits(c).over;
          b.className = "point " + kind + (exceeds ? " over" : "");
          b.textContent = symbols[kind];
          b.title =
            speed +
            " mm/s · " +
            cycle +
            " ms · " +
            namesShort[kind] +
            (exceeds ? " · Above slide limit" : "");
          b.setAttribute("aria-label", b.title);
          b.onclick = () => {
            target = c;
            sync();
            err();
            refresh();
          };
          el.append(b);
        }
        n++;
        if (n < speeds.length) {
          setTimeout(row, 0);
          return;
        }
        for (const ct of [null, ...cycles]) {
          const axis = document.createElement("span");
          axis.textContent = ct && (ct - 240) % 60 === 0 ? ct : "";
          el.append(axis);
        }
        $("gridStatus").textContent = cycles.length * speeds.length + " lines tested";
        $("cueLegend").innerHTML =
          Object.entries(tally)
            .filter(([k, v]) => k !== "control" || v)
            .map(
              ([k, v]) =>
                '<span><i class="point ' +
                k +
                '">' +
                symbols[k] +
                "</i>" +
                namesShort[k] +
                " <b>" +
                v +
                "</b></span>",
            )
            .join("") +
          (pane.querySelector("button.point.over")
            ? '<span><i class="point over"></i>Above slide limit</span>'
            : "");
        highlight();
      }
      row();
    }
    function applySource(next, idx = -2) {
      if (next.plan.item !== item) throw new Error("Wrong program");
      plan = next.plan;
      target = next.target;
      $("studyCase").value = String(idx);
      sync();
      err();
      refresh();
      field();
    }
    $("studyCase").onchange = () => {
      const i = Number($("studyCase").value);
      if (i >= 0) applySource(fromStudy(item, i), i);
      else
        applySource(
          {
            plan: prepare(item, structuredClone(item.case)),
            target: { ...item.case, faults: [], mismatch: 1 },
          },
          -1,
        );
    };
    $("updateLab").onclick = () => {
      const scan = Number($("cueScan").value),
        delay = Number($("cueStartup").value);
      if (
        !Number.isInteger(scan) ||
        scan < 4 ||
        scan > 25 ||
        !Number.isInteger(delay) ||
        delay < 0 ||
        delay > 1000 ||
        $("cueStartup").value === ""
      ) {
        err("Enter a whole scan period from 4 to 25 ms and a startup pause from 0 to 1,000 ms.");
        return;
      }
      target = {
        ...target,
        scan,
        mismatch: Number($("cuePlant").value),
        faults: delay ? [{ kind: "pause", at: 0, span: delay }] : [],
      };
      err();
      refresh();
      field();
    };
    $("useRun").onclick = () => {
      try {
        const next = prepare(item, structuredClone(getSource()));
        applySource({ plan: next, target: { ...next.source, faults: [], mismatch: 1 } });
      } catch (e) {
        err("Use a replay with one disturbance and a visible failure in the original program.");
      }
    };
    const save = () =>
      download("cellproof-" + item.project + "-timing.json", JSON.stringify(current, null, 2));
    $("saveLab").onclick = save;
    $("studyCase").value = "-1";
    sync();
    refresh();
    field();
    return {
      save,
      applySource,
      dispose() {
        active = false;
      },
    };
  }
  globalThis.CellLab = { prepare, compare, category, state, mount, fromStudy, restore };
})();
