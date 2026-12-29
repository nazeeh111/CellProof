/* The ordinary offline studio accepts one unchanged source unit, a saved
 * binding or a portable regression. All files are local and session-only. */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const { node, action, put, wait } = CellReceipt;
  function mount(save) {
    const root = $("importLab");
    root.innerHTML = `
      <div class="cpTitle"><div><h1>Test my controller</h1>
       <p>Find a wrong credit even when both bin totals match.</p></div>
       <button id="openTicket">Open regression</button>
       <input hidden type="file" id="ticketFile" accept=".html,.json">
      </div>
      <section class="panel inner" id="intake">
       <div id="dropSource">
        <div class="cpTitle"><div><h2 id="sourceHeading">Drop a Structured Text file here</h2>
        <p id="sourceDetail" class="note">One cyclic FUNCTION_BLOCK or PROGRAM · UTF-8 · local files only</p></div>
        <div class="cpActions"><input type="file" id="sourceFile" hidden accept=".st,.txt">
        <button id="chooseSource" class="primary">Choose .st</button>
        <button id="pasteSource">Paste code</button></div></div>
        <div class="cpActions" id="examples"><span class="note">Try an example</span>
        <button id="parcelExample" class="text">Pause on receipt</button>
        <button id="laneExample" class="text">One-scan error after packet loss</button>
        <button id="timerExample" class="text">Timer with saved map</button></div>
       </div>
       <div id="pastePanel" hidden><label for="sourceText">Structured Text</label>
        <textarea id="sourceText" rows="10" spellcheck="false" autocapitalize="off"></textarea>
        <div class="cpActions"><button id="useText" class="primary">Read declarations</button>
        <button id="cancelPaste">Cancel</button></div></div>
       <details id="equalIO"><summary>Same signals, different causes</summary>
         <p class="note">These four programs agree on every ordinary input history. Run a program, then inspect which private values carry the error. Each challenge uses the same two recordings after reduction.</p>
         <div class="cpActions"><button id="logic1">Logic A</button><button id="logic4">Logic B</button>
           <button id="logic0">Logic C</button><button id="logic3">Logic D</button></div>
       </details>
       <details id="support"><summary>Which controllers can I use?</summary>
       <p>Use one symbolic sorting block with a persistent receipt ID, ticketed pick and separate good, reject and credited ID fields. Idle can be a BOOL or phase 5. You can observe a written local variable. A total alone cannot show which item was credited.</p>
       <p class="note">Supported here are 8–32 bit integers, BOOL, millisecond TIME, scalar locals, constants, IF, CASE, FOR, WHILE, RETURN, selected conversions and standard timers, edges, latches and counters. There is a 256-iteration budget per scan. Vendor instructions, hardware addresses, multiple source units, arrays and tasks require a different integration. This bounded compiler emits WebAssembly for the simulator.</p>
       </details>
      </section>
      <section class="panel inner" id="setupTicket" hidden>
        <div class="cpTitle"><div><h2 id="mapTitle"></h2><p id="mapStatus" class="note"></p></div>
          <div class="cpActions">
          <input hidden type="file" id="mapFile" accept=".json"><button id="loadMap">Load map</button>
          <button id="saveMap">Save map</button><button id="adapterFile">Adapter C</button></div>
        </div>
        <details id="mapDetails"><summary>Review signal assignments</summary>
          <p class="note">Map by meaning. Check polarity and units. Leave unused plant signals open. For extra declared inputs choose a constant. At the outputs an inverted idle flag means busy.</p>
          <div class="cpMap"><div><h3>Cell to PLC</h3><div id="bindInputs"></div></div>
            <div><h3>PLC to cell</h3><div id="bindOutputs"></div><div id="tieOff"></div></div></div>
          <div class="cpActions"><button id="probeMap">Test remaining choices</button><button id="resetMap">Restore name suggestions</button></div>
          <div id="mapAdvice" role="status"></div>
        </details>
        <details id="adapterDetails"><summary>Source and generated adapter</summary><pre id="declaredSource"></pre><pre id="generatedCode"></pre></details>
        <div class="cpSettings">
         <label>Work order<input type="text" id="importLot" value="GRGR" maxlength="6" spellcheck="false"></label>
         <label>Trigger<select id="importFault"><option value="either">Either fault</option><option value="pause">Pause</option><option value="link">Delayed receipt</option></select></label>
         <label>Scan · ms<input type="number" id="importScan" value="10" min="4" max="25"></label>
         <label>Bus · ms<input type="number" id="importBus" value="7" min="2" max="21"></label>
         <button class="primary" id="findCredit">Find wrong credit</button>
        </div>
        <details id="dynamics"><summary>Motion, network and phase</summary>
          <div id="extraSettings" class="cpSettings"></div>
          <label class="toggle"><input id="importLaw" type="checkbox"> Alternate motion and network dynamics</label>
          <p class="note">Use G for good and R for reject. A test order needs two to six workpieces. The no-fault control must complete correctly first.</p>
        </details>
      </section>
      <div class="cpActions" id="ticketProgress"><p role="status" id="intakeStatus"></p>
        <button id="stopCredit" hidden>Cancel</button></div>
      <div id="ticketResults" class="cpFlow" hidden></div>`;
    let block = null,
      map = null,
      report = null,
      epoch = 0;
    const params = [
      ["scan", "Scan", 4, 25, "importScan"],
      ["bus", "Bus", 2, 21, "importBus"],
      ["rx", "Input delay · ms", 0, 17],
      ["tx", "Output delay · ms", 0, 14],
      ["offset", "Bus offset · ms", 0, 20],
      ["speed", "Belt · mm/s", 550, 1500],
      ["brake", "Coast · ms", 3, 60],
      ["dwell", "Inspection · ms", 10, 150],
      ["cycle", "Transfer · ms", 210, 700],
    ];
    for (const [key, label, min, max, id] of params) {
      if (id) continue;
      const field = node("label", label),
        input = node("input", null);
      Object.assign(input, { id: "setting" + key, type: "number", min: String(min), max: String(max) });
      field.append(input);
      $("extraSettings").append(field);
    }
    function settings(job, kind) {
      $("importLot").value = job.lot;
      $("importFault").value = kind;
      $("importLaw").checked = !!job.mismatch;
      for (const [k, , , , id] of params) $(id || "setting" + k).value = String(job[k]);
    }
    settings({ ...CellData.defaults, lot: "GRGR" }, "either");
    function job() {
      const j = {
        ...CellData.defaults,
        lot: $("importLot").value.trim().toUpperCase(),
        mismatch: +$("importLaw").checked,
      };
      for (const [key, label, min, max, id] of params) {
        const value = $(id || "setting" + key).value;
        if (!value || !Number.isInteger(+value) || +value < min || +value > max)
          throw Error(label + " must be an integer between " + min + " and " + max + ".");
        j[key] = +value;
      }
      return j;
    }
    function message(text, cls = "") {
      put("intakeStatus", text);
      $("intakeStatus").className = cls;
    }
    function busy(working) {
      $("stopCredit").hidden = !working;
      $("findCredit").disabled = working || $("saveMap").disabled;
      $("probeMap").disabled = working;
    }
    function invalidate() {
      epoch++;
      report = null;
      $("ticketResults").hidden = true;
      $("ticketResults").replaceChildren();
      $("mapAdvice").replaceChildren();
      message("");
      busy(false);
    }
    function redraw() {
      invalidate();
      const { roles, canBind, bind, connect } = CellAdapter;
      $("setupTicket").hidden = false;
      put("declaredSource", block.source);
      const count = Object.keys(map.signals).length;
      put("mapTitle", count + " of " + roles.length + " cell signals mapped");
      const options = (target, text, value) => {
        const opt = node("option", text);
        opt.value = value;
        target.append(opt);
      };
      const pins = new Map(block.ports.map((v) => [v.key, v]));
      const mapped = new Set(Object.values(map.signals).map((l) => l.name.toUpperCase()));
      $("bindInputs").replaceChildren();
      $("bindOutputs").replaceChildren();
      for (const role of roles) {
        const link = map.signals[role.key],
          sel = node("select", null);
        sel.id = "bind-" + role.key;
        const label = node("label", role.label);
        label.htmlFor = sel.id;
        options(sel, role.out ? "Choose output" : "Unused", "");
        for (const v of block.ports)
          if (canBind(v, role))
            options(sel, v.raw + " · " + v.type + (v.scope === "VAR" ? " · local" : ""), v.key);
        sel.value = link?.name.toUpperCase() || "";
        const invert = node("input", null);
        invert.type = "checkbox";
        invert.checked = !!link?.invert;
        invert.setAttribute("aria-label", "Invert " + role.label);
        invert.disabled = link?.type !== "BOOL";
        const inv = node("label", null, "cpFlip");
        inv.append(invert, "Invert");
        const row = node("div", null, "cpPin" + (role.out && !link ? " cpRequired" : ""));
        row.append(label, sel, inv);
        $(role.out ? "bindOutputs" : "bindInputs").append(row);
        const assign = () => {
          const v = pins.get(sel.value);
          connect(map, role, v, v?.type === "BOOL" && invert.checked);
          redraw();
          $(sel.id).focus();
        };
        sel.onchange = () => {
          invert.checked = false;
          assign();
        };
        invert.onchange = assign;
      }
      const extras = block.ports.filter((v) => v.scope === "VAR_INPUT" && !mapped.has(v.key));
      $("tieOff").replaceChildren();
      if (extras.length) $("tieOff").append(node("h3", "Unassigned inputs"));
      for (const v of extras) {
        const field = node("label", v.raw + " · " + v.type, "cpPin"),
          sel = node("select", null);
        options(sel, "Choose or map", "");
        options(sel, "Constant 0", "0");
        options(sel, "Constant 1", "1");
        sel.value = Object.hasOwn(map.constants, v.raw) ? String(map.constants[v.raw]) : "";
        sel.onchange = () => {
          if (sel.value === "") delete map.constants[v.raw];
          else
            Object.defineProperty(map.constants, v.raw, {
              value: +sel.value,
              configurable: true,
              enumerable: true,
              writable: true,
            });
          redraw();
        };
        field.append(sel);
        $("tieOff").append(field);
      }
      let ready = false;
      try {
        bind(block, map);
        put("generatedCode", CellAdapter.adapter(block, map));
        put(
          "mapStatus",
          "Types and directions match. Confirm the suggested meanings. The same map will be used for every edit.",
        );
        $("mapStatus").className = "note";
        ready = true;
      } catch (err) {
        put("mapStatus", err.message);
        $("mapStatus").className = "bad";
        put("generatedCode", "Complete the binding to generate the adapter.");
        $("mapDetails").open = true;
      }
      $("adapterFile").disabled = $("saveMap").disabled = $("findCredit").disabled = !ready;
      $("probeMap").hidden = ready;
    }
    function source(text, mapping = null, filename = "", reuse = true) {
      const parsed = CellST.parse(text);
      let next = mapping;
      if (next) CellAdapter.bind(parsed, next);
      let reused = false;
      if (reuse && !next && map && map.pou.toUpperCase() === parsed.name.toUpperCase()) {
        try {
          CellAdapter.bind(parsed, map);
          next = map;
          reused = true;
        } catch {}
      }
      block = parsed;
      map = next || CellAdapter.propose(block);
      $("pastePanel").hidden = true;
      $("sourceText").value = "";
      put("sourceHeading", block.name);
      put(
        "sourceDetail",
        (filename ? filename + " · " : "") +
          block.kind +
          " · " +
          (reused ? "Reused signal map" : mapping ? "Saved signal map" : "Declarations read locally"),
      );
      $("mapDetails").open = false;
      $("adapterDetails").open = false;
      redraw();
    }
    const phase = {
      search: "Trying receipt timings",
      reduce: "Reducing the order and interval",
      certify: "Checking shorter outages",
    };
    async function run(operation) {
      const id = ++epoch;
      busy(true);
      message("Checking the healthy order…");
      const tick = async (text) => {
        message(text);
        await wait();
        if (id !== epoch) throw Error("Cancelled.");
      };
      try {
        await tick("Compiling the controller locally…");
        const doc = await operation((x) => tick(phase[x.step] + " · " + x.simulations + " simulations"));
        await tick("Tracing the credit and testing candidate edits…");
        if (doc.source !== block?.source || doc.mapping !== map) {
          source(doc.source, doc.mapping);
          settings(doc.request.job, doc.request.kind);
        }
        report = CellReceipt.review($("ticketResults"), doc, save);
        message("Reproduced on " + doc.original.rows.length + " scans. The healthy control passes.", "ok");
        $("ticketResults").scrollIntoView?.({ block: "start" });
        return doc;
      } catch (err) {
        if (id === epoch) message(err.message, "bad");
      } finally {
        if (id === epoch || report) busy(false);
      }
    }
    async function search() {
      invalidate();
      return run((update) =>
        CellTrial.search(
          CellAdapter.setup(block.source, map),
          { job: job(), kind: $("importFault").value },
          update,
        ),
      );
    }
    async function load(doc) {
      if (doc.format === "cellproof.signals.v1") {
        if (!block) throw Error("Open your .st file first.");
        CellAdapter.bind(block, doc);
        map = doc;
        redraw();
        message("Saved map loaded.", "ok");
        return;
      }
      if (doc.format !== "cellproof.ticket.v1")
        throw Error("Choose a ticket regression or a saved signal map.");
      return run((update) => CellTrial.reproduce(doc, update));
    }
    async function open(file) {
      if (!file) return;
      try {
        if (/\.(html?|json)$/i.test(file.name))
          return await load(CellTrial.read(await CellTrial.input(file, 5000000)));
        source(await CellTrial.input(file), null, file.name);
      } catch (err) {
        message(file.name + " · " + err.message, "bad");
      }
    }
    function useExample(index) {
      const example = CellData.importExamples[index];
      source(
        example.source,
        example.mapping ? structuredClone(example.mapping) : null,
        example.name + ".st",
        false,
      );
      settings({ ...CellData.defaults, lot: index === 2 ? "GRGRR" : "GRGR" }, index === 1 ? "link" : "pause");
      return search();
    }
    for (const id of ["sourceFile", "mapFile", "ticketFile"]) {
      $(id).onchange = async (e) => {
        const file = e.target.files[0];
        e.target.value = "";
        await open(file);
      };
    }
    $("parcelExample").onclick = () => useExample(0);
    $("laneExample").onclick = () => useExample(1);
    for (const example of CellData.equalIO) {
      $("logic" + example.index).onclick = () => {
        source(example.source, null, example.name, false);
        settings({ ...CellData.defaults, lot: "GRGR" }, "pause");
        return search();
      };
    }
    $("timerExample").onclick = () => useExample(2);
    $("chooseSource").onclick = () => $("sourceFile").click();
    $("openTicket").onclick = () => $("ticketFile").click();
    $("pasteSource").onclick = () => {
      $("pastePanel").hidden = false;
      $("sourceText").focus();
    };
    $("cancelPaste").onclick = () => {
      $("pastePanel").hidden = true;
    };
    $("useText").onclick = () => {
      try {
        source($("sourceText").value);
      } catch (err) {
        message(err.message, "bad");
      }
    };
    $("loadMap").onclick = () => $("mapFile").click();
    $("saveMap").onclick = () => save(block.name + "-signals.json", JSON.stringify(map, null, 2) + "\n");
    $("adapterFile").onclick = () => save("adapter.c", CellAdapter.adapter(block, map), "text/plain");
    $("resetMap").onclick = () => {
      map = CellAdapter.propose(block);
      redraw();
    };
    $("probeMap").onclick = async () => {
      const id = ++epoch;
      busy(true);
      const e = $("mapAdvice");
      e.replaceChildren();
      try {
        const guess = await CellWiring.probe(block, map, async (i, total) => {
          put("mapAdvice", "Testing " + i + " / " + total + " possible bindings…");
          await wait();
          if (id !== epoch) throw Error("Cancelled.");
        });
        if (id !== epoch) return;
        e.replaceChildren(
          node(
            "p",
            guess.passed +
              " / " +
              guess.tried +
              " bindings passed two short jobs. Check the signal meanings before accepting any suggestions.",
          ),
        );
        if (guess.common.length) {
          e.append(
            node(
              "p",
              guess.common
                .map(({ r, link }) => r.label + " → " + link.name + (link.invert ? " (inverted)" : ""))
                .join(" · "),
            ),
          );
          e.append(
            action("Apply shared choices", () => {
              for (const { r, link } of guess.common) map.signals[r.key] = link;
              redraw();
            }),
          );
        }
      } catch (err) {
        if (id === epoch) put("mapAdvice", err.message);
      } finally {
        if (id === epoch) busy(false);
      }
    };
    $("findCredit").onclick = search;
    $("stopCredit").onclick = () => {
      epoch++;
      busy(false);
      message("Test cancelled.");
      $("mapAdvice").replaceChildren();
    };
    for (const field of root.querySelectorAll("#dynamics input,.cpSettings input,#importFault"))
      field.oninput = invalidate;
    return {
      load,
      open,
      check: (file) => report?.check(file, file.name),
      save: () => {
        if (report) report.save();
        else if (block && !$("saveMap").disabled) $("saveMap").click();
        else message("Import a block and complete the signal map before exporting.");
      },
    };
  }
  globalThis.CellImporter = Object.freeze({ mount });
})();
