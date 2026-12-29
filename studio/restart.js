/* Reset the simulated task between scans. The plant and receiver live on. */
(() => {
  "use strict";
  const data = CellData.restart;
  const names = {
    volatile: "All state lost",
    totals_first: "Totals first",
    ticket_first: "Ticket first",
    late: "Saved one scan late",
    truncated: "Three bits",
    blind: "Five bits · no input",
    number: "Four bits · receipt",
    tray: "Four bits · receipt + tray",
  };
  const $ = (id) => document.getElementById(id);
  const { node, action, table, put } = CellReceipt;
  const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
  function stable(v) {
    if (Array.isArray(v)) return v.map(stable);
    return v && typeof v === "object"
      ? Object.fromEntries(
          Object.keys(v)
            .sort()
            .map((k) => [k, stable(v[k])]),
        )
      : v;
  }
  const time = (t) => t.toLocaleString("en-US") + " ms";
  const ledger = (r) => r[29] + " / " + r[30] + " · #" + r[31];
  function changes(values) {
    return values.flatMap((v, i) => (!i || !same(v, values[i - 1]) ? [[i, v]] : []));
  }
  function record(job, cut) {
    const modes = {};
    for (const { name } of data.policies) {
      const { trace, markers } = CellSim.reboot(name, job, cut);
      modes[name] = { commands: changes(trace.rows.map((r) => r.slice(24))), markers: changes(markers) };
    }
    return { format: "cellproof.restart.v1", case: job, restart: cut, modes };
  }
  function restore(doc) {
    if (
      doc.format !== "cellproof.restart.v1" ||
      !same(Object.keys(doc.case).sort(), Object.keys(CellData.defaults).sort()) ||
      !doc.case.faults.every((f) => same(Object.keys(f).sort(), ["at", "kind", "span"])) ||
      doc.restart === "probes" ||
      !same(stable(record(doc.case, doc.restart)), stable(doc))
    )
      throw Error("Restart history did not reproduce.");
    return {
      case: doc.case,
      cut: doc.restart === "every" ? doc.case.scan : doc.restart,
      mode: "late",
      every: doc.restart === "every",
    };
  }
  function mount(save, current) {
    $("restartLab").innerHTML = `
      <div class="cpTitle"><div><h1>Restart between scans</h1>
        <p>Reset the task while the belt, robot, network and receipt register keep their state.</p></div>
        <a class="button" href="../output/restart-projects.zip" download>IEC projects</a></div>
      <section class="panel inner">
        <div class="cpActions"><label for="cutCase">Recorded situation</label><select id="cutCase"></select>
          <button id="useCurrent">Use replay settings</button>
          <label class="toggle"><input id="alwaysCut" type="checkbox"> Restart every positive scan</label></div>
        <div class="cpControls">
          <button id="cutPrev" aria-label="Previous restart scan">−</button>
          <input id="cutTime" type="range" min="1" step="1" aria-label="Restart before this scan">
          <button id="cutNext" aria-label="Next restart scan">+</button>
          <strong id="cutLabel"></strong></div>
        <p id="cutSpec" class="note"></p>
      </section>
      <section class="panel inner"><h2 id="cutHeadline"></h2><p id="cutFacts"></p>
        <div class="cpScroll" id="cutScores"></div>
        <p class="note">Each strip compares the first output after one restart at every possible boundary with the unbroken run. Red marks changed bookings or commands. Amber marks a changed marker alone. Select a strip to rerun the complete order at that cut. The last column checks all seven requirements.</p>
      </section>
      <div class="cpPair">
       <section class="panel inner"><h2>What survived?</h2><p id="cutInsight"></p>
       <div class="cpScroll" id="cutRows"></div>
       <p class="note">G and R are good and reject counts. A marker is a compact record of the previously published booking. The bit patterns shown here are simulated values.</p>
       </section>
       <section class="panel inner"><h2>Choose a recovery profile</h2>
        <select id="cutDecoder" aria-label="Available receipt information"></select>
        <p id="cutClaim"></p>
        <div class="cpActions"><button id="saveDecoder">Save controller</button><button id="saveResetDiff">Save patch</button></div>
        <details><summary>Review the Structured Text edit</summary><pre id="cutDiff"></pre></details>
        <p class="note">The marker must become durable with the booking. These edits assume one outstanding release at most, stable receiver state, up to six items and no missed scan. Device retention is untested.</p>
       </section>
      </div>
      <section class="panel inner"><h2>Why three bits fail</h2>
        <p>All 12 orders below reach the same fourteen PLC inputs at 3,900 ms. Each needs a different booking. Three bits can distinguish only eight possibilities. Choose a history to run the decoder.</p>
        <div id="cutProof" class="cpProof"></div>
        <pre id="cutImage"></pre>
      </section>`;
    let law, cut, job, probes;
    const select = $("cutCase"),
      slider = $("cutTime"),
      all = $("alwaysCut");
    const add = (sel, value, label) => {
      const opt = node("option", label);
      opt.value = value;
      sel.append(opt);
    };
    data.examples.forEach((e, i) => add(select, String(i), e.title));
    add(select, "other", "Custom order");
    const causes = {
      volatile: "A fresh task has no memory of earlier tray counts.",
      totals_first: "A new count paired with an older ticket can repeat a credit.",
      ticket_first: "A new ticket paired with older counts can skip a credit.",
      late: "The previous scan published its output before its marker became durable. A paused or stale first scan can expose the older booking.",
      truncated: "Restoring just the low three bits merges distinct booking histories.",
      blind: "The five-bit marker uniquely identifies the complete booking.",
      number: "Receipt parity resolves two possible booking lengths.",
      tray: "The last tray disambiguates the two extreme six-item orders.",
    };
    function gradient(masks) {
      const tones = ["#d8eae8", "#ba4841", "#ba4841", "#ba4841", "#c17c13", "#ba4841", "#ba4841", "#ba4841"];
      const stops = [];
      for (let i = 1; i < masks.length;) {
        let j = i + 1;
        while (j < masks.length && masks[j] === masks[i]) j++;
        const a = ((i - 1) / (masks.length - 1)) * 100,
          b = ((j - 1) / (masks.length - 1)) * 100;
        stops.push(tones[masks[i]] + " " + a + "% " + b + "%");
        i = j;
      }
      return "linear-gradient(to right," + stops.join(",") + ")";
    }
    function draw() {
      slider.value = String(cut / job.scan);
      const chosen = cut / job.scan,
        how = all.checked ? "every" : cut;
      put("cutLabel", time(cut));
      $("cutNext").disabled = chosen === +slider.max;
      $("cutPrev").disabled = chosen === 1;
      const sample = probes.tray.trace.rows[chosen];
      const stats = [];
      const runs = {};
      for (const { name } of data.policies) {
        const r = CellSim.reboot(name, job, how);
        runs[name] = r;
        const p = probes[name];
        const at = r.trace.rows[chosen],
          end = r.trace.rows.at(-1);
        const test = action(names[name], () => {
          law = name;
          draw();
        });
        test.className = "text";
        test.setAttribute("aria-pressed", String(name === law));
        const strip = action("", (ev) => {
          const size = strip.getBoundingClientRect();
          let pos = ev.detail
            ? 1 + Math.floor(((ev.clientX - size.left) / Math.max(size.width, 1)) * +slider.max)
            : p.masks.findIndex((v) => v);
          if (pos < 1) pos = chosen;
          cut = Math.min(+slider.max, pos) * job.scan;
          law = name;
          all.checked = false;
          draw();
        });
        const divergent = p.masks.filter((m) => m & 3).length;
        strip.className = "cpStrip";
        strip.style.background = gradient(p.masks);
        strip.setAttribute(
          "aria-label",
          names[name] +
            " · " +
            divergent +
            " changed first outputs. Keyboard activation selects the first difference.",
        );
        const cursor = node("span", null);
        cursor.style.left = ((chosen - 1) / Math.max(1, +slider.max - 1)) * 100 + "%";
        strip.append(cursor);
        stats.push([
          test,
          strip,
          divergent,
          ledger(at),
          ledger(end),
          node("span", r.audit.failures || "Pass", r.audit.failures ? "bad" : "ok"),
        ]);
      }
      table(
        $("cutScores"),
        ["Profile", "Single restart", "Changes", "At cursor · G / R · ID", "Final · G / R · ID", "Full job"],
        stats,
        "Eight simulated storage policies",
      );
      const run = runs[law],
        actual = run.trace.rows[chosen];
      const first = run.audit.first;
      const broken = probes[law].audit.failures;
      put(
        "cutHeadline",
        names[law] +
          " · " +
          (broken ? "control already fails" : first ? first.code + " at " + time(first.ms) : "job passes"),
      );
      put(
        "cutFacts",
        "Receipt #" +
          sample[23] +
          " · " +
          (sample[10] ? "permitted" : "paused") +
          " · " +
          (sample[11] ? "fresh" : "stale") +
          ". The unbroken task reports " +
          ledger(sample) +
          ", the restarted task reports " +
          ledger(actual) +
          ".",
      );
      put("cutInsight", causes[law]);
      const check = [$("cutDecoder").value, law];
      const rows = [];
      for (const i of [chosen - 1, chosen, chosen + 1]) {
        if (!run.trace.rows[i]) continue;
        for (const name of new Set(check)) {
          const r = runs[name],
            bitstring = r.markers[i].toString(2).padStart(name === "blind" ? 5 : 4, "0");
          rows.push([
            time(i * job.scan),
            names[name],
            ledger(r.trace.rows[i]),
            ["volatile", "ticket_first", "totals_first"].includes(name) ? "—" : bitstring,
          ]);
        }
      }
      table($("cutRows"), ["Time", "Profile", "Booking", "Output word"], rows, "Before and after the reset");
    }
    function choose(example) {
      ({ case: job, cut, mode: law } = example);
      all.checked = !!example.every;
      probes = Object.fromEntries(data.policies.map((p) => [p.name, CellSim.reboot(p.name, job, "probes")]));
      slider.max = String(probes.tray.trace.rows.length - 1);
      put(
        "cutSpec",
        job.lot +
          " · " +
          (job.mismatch ? "alternate" : "nominal") +
          " · scan " +
          time(job.scan) +
          " · bus " +
          time(job.bus) +
          " · " +
          (job.faults.map((f) => f.kind + " for " + time(f.span) + " at " + time(f.at)).join(", ") ||
            "no disturbance") +
          " · " +
          slider.max +
          " candidate cuts",
      );
      draw();
    }
    select.onchange = () => {
      if (select.value === "other") return $("useCurrent").click();
      choose(data.examples[Number(select.value)]);
    };
    $("useCurrent").onclick = () => {
      const c = current(),
        ref = CellSim.reboot("tray", c, "probes");
      const r = ref.trace.rows.find((r) => r[31] > 0);
      select.value = "other";
      choose({ case: c, cut: r ? r[0] + c.scan : c.scan, mode: "totals_first" });
    };
    slider.oninput = () => {
      cut = Number(slider.value) * job.scan;
      draw();
    };
    all.onchange = draw;
    $("cutPrev").onclick = () => {
      cut = Math.max(job.scan, cut - job.scan);
      draw();
    };
    $("cutNext").onclick = () => {
      cut = Math.min(+slider.max * job.scan, cut + job.scan);
      draw();
    };
    const decoder = $("cutDecoder");
    for (const p of data.policies.filter((p) => p.source)) add(decoder, p.name, names[p.name]);
    decoder.value = "tray";
    function showDecoder() {
      const p = data.policies.find((x) => x.name === decoder.value);
      put("cutDiff", p.patch);
      put(
        "cutClaim",
        {
          tray: "12 marker values with ID and tray.",
          number: "13 values with only the receipt ID.",
          blind: "28 values without a receipt.",
        }[p.name] + " Each successive credit changes one bit.",
      );
      $("saveDecoder").onclick = () => save(p.name + ".st", p.source, "text/plain");
      $("saveResetDiff").onclick = () => save(p.name + ".patch", p.patch, "text/plain");
    }
    decoder.onchange = () => {
      showDecoder();
      draw();
    };
    let image;
    for (const entry of data.proof) {
      const c = {
        ...CellData.defaults,
        lot: entry.lot,
        faults: [{ kind: "pause", at: entry.pause, span: 3901 - entry.pause }],
      };
      const run = CellSim.reboot("tray", c, 3900);
      const row = run.trace.rows[390],
        x = row.slice(10, 24);
      if (
        (image && !same(x, image)) ||
        !same(entry.expected, row.slice(29, 32)) ||
        run.markers[389] !== entry.word
      )
        throw Error("The recovery example changed.");
      image = x;
      const b = action("", () => {
        select.value = "other";
        choose({ case: c, cut: 3900, mode: "tray" });
        $("cutHeadline").scrollIntoView?.({ block: "center" });
      });
      b.append(
        node("strong", entry.lot),
        node("span", ledger(row)),
        node("code", entry.word.toString(2).padStart(4, "0")),
      );
      $("cutProof").append(b);
    }
    put("cutImage", "Common input image    " + image.join("  "));
    select.value = "0";
    showDecoder();
    choose(data.examples[0]);
    return {
      save: () => save("restart.json", JSON.stringify(record(job, all.checked ? "every" : cut)) + "\n"),
      load: (doc) => {
        const item = restore(doc);
        select.value = "other";
        choose(item);
      },
    };
  }
  globalThis.CellRestart = Object.freeze({ mount, record, restore });
})();
