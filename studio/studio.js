(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const data = CellData,
    cases = data.incidents;
  const labels = [
    "Interrupted cycle",
    "False photoeye",
    "Slow braking",
    "Conveyor jam",
    "Arm outage",
    "Inspection timeout",
    "Stale input image",
    "Missed receipt",
  ];
  const titles = [
    "Duplicate count on resume",
    "Pick before seating",
    "Pick while rollers coast",
    "Conveyor fails to restart",
    "Transfer stalls after power returns",
    "Transfer without inspection",
    "Drive runs on expired data",
    "Receipt lost during a pause",
  ];
  const meaning = {
    overcount: "The controller credits a piece twice",
    empty: "The gripper closes before seating",
    coast: "The gripper closes while the rollers move",
    uninspected: "The robot picks before a verdict",
    route: "A piece goes to the wrong bin",
    stall: "The lot misses its return deadline",
    inhibit: "The scan requests motion without a valid input",
    tally: "The credited counts disagree with the lot",
    missing: "A fresh receipt remains uncredited",
    A01: "The workpiece order is incomplete",
    A02: "A transfer violates a physical requirement",
    A03: "A motion command lacks permission",
    A04: "The booked counts disagree with the visible receipts",
    A05: "The job misses a production or return requirement",
    A06: "The grip request lacks a required input",
    A07: "The scan record is inconsistent",
  };
  const eventNames = {
    load: "Load",
    seat: "Nest secured",
    inspect: "Inspection complete",
    grip: "Pick",
    deposit: "Deposit",
    home: "Robot home",
    dry_pick: "Empty pick",
    moving_pick: "Moving pick",
    blind_pick: "Missing inspection",
    misroute: "Wrong bin",
    suspend: "Cycle paused",
    resume: "Cycle resumed",
    discarded: "Old packet discarded",
  };
  const faultNames = [
    "Pause",
    "Eye reflection",
    "Brake delay",
    "Belt jam",
    "Arm outage",
    "Camera dropout",
    "Link loss",
    "Bouncing permit",
    "Pulsed reflection",
    "Extra inertia",
    "Position jam",
    "Power dip",
    "Lens reset",
    "Reordered packets",
    "Eye occlusion",
  ];
  const paths = {
    play: "M6 4l13 8-13 8z",
    pause: "M8 4v16M16 4v16",
    next: "M17 5v14M6 5l9 7-9 7z",
    prev: "M7 5v14M18 5l-9 7 9 7z",
    search: "M16 16l5 5M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0",
    adjust: "M3 7h3m4 0h11M3 17h11m4 0h3M6 5h4v4H6zM14 15h4v4h-4z",
    download: "M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5",
    rotate: "M3 10a9 9 0 1 1 1 7M3 4v6h6",
    target: "M4 12a8 8 0 1 1 16 0 8 8 0 0 1-16 0M12 1v5m0 12v5M1 12h5m12 0h5M11 12h2",
    folder: "M3 19V5h7l3 3h8v11zM3 11h18",
    list: "M9 5h12M9 12h12M9 19h12M3 5l1 1 2-2M3 12l1 1 2-2M3 19l1 1 2-2",
    box: "M3 7l9-5 9 5v10l-9 5-9-5zM3 7l9 5 9-5M12 12v10",
    beam: "M3 6h4v12H3zM17 6h4v12h-4zM9 12h2m2 0h2",
    brake: "M3 14a9 9 0 1 1 18 0M12 14l5-6M7 19h10",
    jam: "M3 14h18v5H3zM7 14V7h10v7M5 4l1 1m13-1-1 1M12 2v2",
    servo: "M4 21h11M6 21v-4l5-6-2-5 3-3 7 6-3 4-4-2M18 11l2 3-2 2m2-2 2 1",
    vision: "M3 7h5l2-3h4l2 3h5v12H3zM9 13a3 3 0 1 0 6 0 3 3 0 1 0-6 0",
    network: "M5 4h5v5H5zM14 15h5v5h-5zM10 6h7v5M7 13v5h7M3 21 21 3",
    edge: "M3 18h7V6h11M15 13l6 6m0-6-6 6",
    restart: "M4 10a8 8 0 1 1 2 8M4 4v6h6M10 9v6m4-6v6",
  };
  function icon(name) {
    return (
      '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="' +
      paths[name] +
      '"/></svg>'
    );
  }
  document.querySelectorAll("[data-icon]").forEach((el) => (el.outerHTML = icon(el.dataset.icon)));
  const esc = (s) =>
    String(s)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  const ms = (x) => x.toLocaleString("en-US") + " ms";
  const pid = (v) => "P" + String(v).padStart(2, "0");
  const same = (a, b) =>
    Object.keys(data.defaults).every((k) =>
      k === "faults"
        ? a.faults.length === b.faults.length &&
          a.faults.every((f, i) => ["kind", "at", "span"].every((p) => f[p] === b.faults[i][p]))
        : a[k] === b[k],
    );
  const last = (t) => t.rows.at(-1);
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  let lab = null,
    importer = null,
    restartLab = null,
    camera = null;
  let frameHandle = 0,
    index = 0,
    item,
    job,
    traces,
    mode = 0,
    cursor = 0,
    visible = 0,
    tab = "replay",
    failure,
    custom = false,
    log = [],
    playing = false,
    angle = 0.58;
  const codeFor = { dry_pick: "empty", moving_pick: "coast", blind_pick: "uninspected", misroute: "route" };
  const phases = [
    "Inhibited",
    "Conveying",
    "Waiting for release",
    "Pick requested",
    "Transfer",
    "Lot complete",
  ];
  function findProblem(trace) {
    const hazards = [];
    for (const [t, event] of trace.events) if (codeFor[event]) hazards.push({ ms: t, code: codeFor[event] });
    for (const r of trace.rows) {
      if (r[29] > r[7] || r[30] > r[8]) {
        hazards.push({ ms: r[0], code: "overcount" });
        break;
      }
      if (r[10] && r[11] && r[23] > r[31]) {
        hazards.push({ ms: r[0], code: "missing" });
        break;
      }
      if ((!r[10] || !r[11]) && (r[24] || r[25] || r[26])) {
        hazards.push({ ms: r[0], code: "inhibit" });
        break;
      }
    }
    if (hazards.length) return hazards.sort((a, b) => a.ms - b.ms)[0];
    const r = last(trace);
    if (r[2] || r[6] !== trace.case.lot.length) return { ms: r[0], code: "stall" };
    if (r[29] !== r[7] || r[30] !== r[8]) return { ms: r[0], code: "tally" };
    const first = CellSim.review(trace)?.first;
    if (first?.code === "A04") {
      const i = first.ms / trace.case.scan;
      const before = trace.rows[i - 1]?.[31],
        after = trace.rows[i][31];
      if (after < before) return { ms: first.ms, code: "rollback", before, after };
    }
    return first || null;
  }
  function explain(f) {
    if (f?.code === "rollback")
      return (
        "The booked ID fell from " +
        f.before +
        " to " +
        f.after +
        " at " +
        ms(f.ms) +
        ". Step forward to see the next credit."
      );
    return f ? meaning[f.code] + " at " + ms(f.ms) + "." : "The local monitor found no failure in this run.";
  }
  function download(name, text, type = "application/json") {
    const url = URL.createObjectURL(new Blob([text], { type }));
    const a = document.createElement("a");
    a.download = name;
    a.href = url;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
  }
  function run(c, hint = "") {
    stop();
    $("error").hidden = true;
    const next = item.variants.map((v) => CellSim.replay(v, c));
    traces = next;
    job = c;
    mode = 0;
    failure = findProblem(traces[0]);
    custom = !same(job, item.case);
    const first = traces[0].rows,
      fms = failure?.ms ?? Math.floor(last(traces[0])[0] * 0.25);
    const done = traces.map((t) => t.events.filter((e) => e[1] === "home").at(-1)?.[0] || 0);
    const limit = last(traces[0])[0];
    const latestFault = Math.max(0, ...c.faults.map((f) => f.at + f.span));
    visible = traces.some((t) => last(t)[2])
      ? limit
      : Math.min(limit, Math.ceil((Math.max(...done, latestFault, fms) + 120) / 250) * 250);
    visible = Math.min(first.length - 1, Math.ceil(visible / c.scan));
    $("scrub").max = visible;
    $("title").textContent = isOptical()
      ? "A photoeye fault that looks like braking"
      : custom
        ? labels[index] + " · Custom run"
        : titles[index];
    $("finding").textContent = hint || explain(failure);
    $("reset").hidden = !custom;
    $("pauseHere").disabled = job.faults.length >= 8;
    const limits = CellSim.pathLimits(job);
    $("motionWarning").hidden = !limits.over;
    $("motionWarning").textContent = limits.over
      ? "Robot path · Peak return speed " +
        limits.y.toFixed(3) +
        " m/s exceeds the " +
        data.axes.y_travel.limit_m_s +
        " m/s slide limit. Use at least " +
        limits.minimum +
        " ms of nominal robot service for this order. The controller checks below are separate."
      : "";
    $("runLabel").textContent = custom && !isOptical() ? "Local comparison" : "Archived scenario";
    $("jump").disabled = !failure;
    $("timeEnd").textContent = ms(visible * c.scan);
    $("settings").textContent =
      "Lot " +
      c.lot +
      "  ·  Scan " +
      c.scan +
      " ms  ·  Bus " +
      c.bus +
      " ms  ·  I/O delay " +
      c.rx +
      " / " +
      c.tx +
      " ms  ·  " +
      (c.mismatch ? "Alternate dynamics" : "Nominal dynamics");
    setTab("replay");
    selectMode(0);
    seek(Math.ceil(fms / c.scan));
    review();
    wireDownloads();
  }
  function choose(i) {
    lab?.dispose();
    lab = null;
    camera = null;
    index = i;
    item = cases[i];
    $("incidentMobile").value = i;
    document
      .querySelectorAll("#incidentList button")
      .forEach((b, n) => b.setAttribute("aria-pressed", i === n));
    run(structuredClone(item.case));
  }
  function selectMode(i) {
    mode = i;
    $("before").setAttribute("aria-pressed", i === 0);
    $("after").setAttribute("aria-pressed", i === 1);
    const t = traces[mode],
      f = findProblem(t);
    log = t.events.map(([time, k, id, val]) => ({
      time,
      text: eventNames[k] + (k === "deposit" ? (val ? " · reject" : " · good") : ""),
      tag: id && k !== "discarded" ? pid(id) : "",
      bad: !!codeFor[k],
    }));
    if (f && !log.some((r) => r.time === f.ms && r.bad)) {
      log.push({
        time: f.ms,
        text:
          {
            overcount: "Duplicate credit",
            stall: "Job incomplete",
            inhibit: "Inhibited command",
            tally: "Count mismatch",
            missing: "Missing receipt credit",
            rollback: "Booked ID reset",
          }[f.code] || "Failure",
        bad: true,
        tag: "",
      });
    }
    for (const f of job.faults)
      if (!["pause", "bounce"].includes(f.kind)) {
        const label = faultNames[data.kinds.indexOf(f.kind)];
        log.push(
          { time: f.at, text: label + " starts", tag: "" },
          { time: f.at + f.span, text: label + " ends", tag: "" },
        );
      }
    log.sort((a, b) => a.time - b.time);
    seek(Math.min(cursor, visible));
  }
  function logHTML(from, to, current) {
    return log
      .slice(from, to)
      .map(
        (e, i) =>
          '<button class="eventRow ' +
          (current === from + i ? "current " : "") +
          (e.bad ? "bad" : "") +
          '" data-time="' +
          e.time +
          '"><time>' +
          ms(e.time) +
          "</time>" +
          esc(e.text) +
          "<span>" +
          e.tag +
          "</span></button>",
      )
      .join("");
  }
  function seek(i) {
    if (!traces) return;
    cursor = clamp(Math.round(i), 0, visible);
    $("scrub").value = cursor;
    const [a, b] = traces.map((t) => t.rows[cursor]),
      r = mode ? b : a,
      time = r[0];
    $("countTime").textContent = $("timeNow").textContent = ms(time);
    $("part").textContent = r[2] ? pid(r[2]) : "";
    $("activity").textContent = !r[10] ? "Paused" : !r[11] ? "Awaiting input" : phases[r[32]];
    $("prev").disabled = cursor === 0;
    $("next").disabled = cursor === visible;
    const totals = (r, at) => [r[at], r[at + 1], r[at] + r[at + 1]];
    const physA = totals(a, 7),
      physB = totals(b, 7),
      plcA = totals(a, 29),
      plcB = totals(b, 29);
    const diverged = physA.some((v, j) => v !== physB[j]);
    $("physicalLabel").textContent = diverged ? "Physical¹" : "Physical";
    $("physicalLabel").title = diverged
      ? "Original and repaired physical counts, in that order"
      : "Physical releases";
    $("ledger").innerHTML = physA
      .map((v, j) => {
        const actual = diverged ? v + " / " + physB[j] : v;
        const discrepancy = plcA[j] > v;
        return (
          "<tr><td>" +
          ["Good", "Reject", "Total"][j] +
          "</td><td>" +
          actual +
          '</td><td class="' +
          (discrepancy ? "bad" : "") +
          '">' +
          plcA[j] +
          '</td><td class="' +
          (plcB[j] > physB[j] ? "bad" : (discrepancy || diverged) && plcB[j] === physB[j] ? "ok" : "") +
          '">' +
          plcB[j] +
          "</td></tr>"
        );
      })
      .join("");
    $("countTime").textContent = (diverged ? "¹ Original / repair · " : "") + ms(time);
    $("telemetry").innerHTML = [
      ["Position", r[2] ? (r[3] / 1000).toFixed(1) + " mm" : "–"],
      ["Belt", r[4] + " mm/s"],
      ["Input age", r[1] < 0 ? "–" : ms(r[1])],
      ["Receipt / booked", r[23] + " / " + r[31]],
    ]
      .map(([k, v]) => "<div><label>" + k + "</label><b>" + v + "</b></div>")
      .join("");
    const current = log.findLastIndex((e) => e.time <= time),
      from = clamp(current - 2, 0, Math.max(log.length - 5, 0));
    $("log").innerHTML = logHTML(from, from + 5, current);
    if (tab === "replay") {
      Twin.draw($("cell"), r, traces[mode].events, job.lot, angle);
      timeline();
    }
  }
  function timeline() {
    const el = $("waves"),
      w = el.clientWidth,
      h = el.clientHeight;
    if (!w) return;
    const dpr = Math.max(1, window.devicePixelRatio || 1);
    if (el.width !== Math.round(w * dpr) || el.height !== Math.round(h * dpr)) {
      el.width = w * dpr;
      el.height = h * dpr;
    }
    const ctx = el.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    const l = w < 460 ? 78 : 109,
      right = w - 9,
      span = right - l,
      end = visible * job.scan;
    const x = (t) => l + (t / end) * span;
    const line = (x1, y1, x2, y2, col, size = 1) => {
      ctx.strokeStyle = col;
      ctx.lineWidth = size;
      ctx.beginPath();
      ctx.moveTo(x1, y1);
      ctx.lineTo(x2, y2);
      ctx.stroke();
    };
    ctx.font = '12px "IBM Plex Sans",sans-serif';
    ctx.textBaseline = "middle";
    for (const f of job.faults) {
      ctx.fillStyle = "#fbefe7";
      ctx.fillRect(x(f.at), 0, Math.max(1, x(f.at + f.span) - x(f.at)), h - 27);
    }
    const step = Math.ceil(end / (w < 430 ? 3 : 6) / 250) * 250;
    for (let t = 0; t <= end; t += step) {
      const xx = x(t);
      line(xx, 0, xx, h - 25, "#e1e8ea");
      ctx.fillStyle = "#506168";
      ctx.textAlign = t === 0 ? "left" : xx > w - 40 ? "right" : "center";
      ctx.fillText((t / 1000).toFixed(2) + " s", xx, h - 12);
    }
    const lanes =
      index === 0
        ? [
            ["Permit", 10],
            ["Arm busy", 20],
            ["Booked ID", 31],
            ["Good", 29],
          ]
        : [
            ["Eye", 12],
            ["In motion", 14],
            ["Arm busy", 20],
            ["Pick", 26],
          ];
    const pitch = (h - 25) / lanes.length;
    for (const [k, [label, j]] of lanes.entries()) {
      const y = (k + 1) * pitch - 6;
      ctx.textAlign = "left";
      ctx.fillStyle = "#445860";
      ctx.fillText(label, 0, y - 8);
      line(l, y, right, y, "#e4e9ea");
      const top = Math.max(1, ...traces.flatMap((t) => t.rows.map((r) => r[j])));
      const changed = traces[0].rows.some((r, i) => r[j] !== traces[1].rows[i][j]);
      for (let n = 0; n <= (changed ? 1 : 0); n++) {
        ctx.strokeStyle = n ? "#795919" : "#176d80";
        ctx.lineWidth = n ? 1.7 : 1.85;
        ctx.setLineDash(n ? [5, 3] : []);
        ctx.beginPath();
        let lastY;
        for (let i = 0; i <= visible; i++) {
          const r = traces[n].rows[i],
            yy = y - (16 * r[j]) / top,
            xx = x(r[0]);
          if (i === 0) ctx.moveTo(xx, yy);
          else if (yy !== lastY || i === visible) {
            ctx.lineTo(xx, lastY);
            ctx.lineTo(xx, yy);
          }
          lastY = yy;
        }
        ctx.stroke();
        ctx.setLineDash([]);
      }
      if (w > 550) {
        ctx.textAlign = "right";
        ctx.fillText(String(traces[mode].rows[cursor][j]), l - 12, y - 8);
      }
    }
    const t = x(cursor * job.scan);
    line(t, 0, t, h - 24, "#1d3039", 1.25);
    ctx.fillStyle = "#1d3039";
    ctx.beginPath();
    ctx.arc(t, 4, 3.5, 0, 2 * Math.PI);
    ctx.fill();
  }
  function stop() {
    if (frameHandle) cancelAnimationFrame(frameHandle);
    frameHandle = 0;
    playing = false;
    $("play").innerHTML = icon("play") + "Play";
  }
  function play() {
    if (playing) {
      stop();
      return;
    }
    if (cursor === visible) seek(0);
    playing = true;
    $("play").innerHTML = icon("pause") + "Pause";
    let start = performance.now(),
      clock = cursor * job.scan;
    const frame = (now) => {
      if (!playing) return;
      clock += (now - start) * Number($("speed").value);
      start = now;
      const next = Math.floor(clock / job.scan);
      if (next !== cursor) seek(next);
      if (cursor === visible) stop();
      else frameHandle = requestAnimationFrame(frame);
    };
    frameHandle = requestAnimationFrame(frame);
  }
  function setTab(name) {
    stop();
    tab = name;
    $("error").hidden = true;
    for (const button of document.querySelectorAll("[data-tab]")) {
      const active = button.dataset.tab === name;
      button.setAttribute("aria-pressed", active);
      $(button.dataset.tab).hidden = !active;
    }
    document.querySelector(".heading").hidden = name.endsWith("Lab");
    if (name === "importLab") {
      importer ??= CellImporter.mount(download);
      $("runLabel").textContent = "Local source";
      $("export").setAttribute("aria-label", "Export regression or signal map");
    } else if (name === "restartLab") {
      restartLab ??= CellRestart.mount(download, () => job);
      wireDownloads();
      $("runLabel").textContent = "Retained state";
      $("export").setAttribute("aria-label", "Export restart comparison");
    } else if (name === "cameraLab") {
      camera ??= CellCamera.mount(item.project === "edge" ? "edge" : "restart", download);
      wireDownloads();
      $("runLabel").textContent = "Camera comparison";
      $("export").setAttribute("aria-label", "Export camera comparison");
    } else if (name === "timingLab") {
      lab ??= CellLab.mount(item, run, download, () => job);
      $("runLabel").textContent = labels[index] + " · Local comparison";
      $("export").setAttribute("aria-label", "Export timing comparison");
    } else {
      $("runLabel").textContent = custom && !isOptical() ? "Local comparison" : "Archived scenario";
      $("export").setAttribute("aria-label", "Export scenario and traces");
    }
    if (name === "replay") seek(cursor);
  }
  function addMap() {
    const names = { joint: "Joint timing", synchronous: "Synchronous I/O", alternate: "Alternate plant" };
    const pane = document.createElement("section");
    pane.className = "panel inner phaseMap";
    pane.innerHTML =
      '<h2>When can this happen?</h2><p class="note">Every bar marks pause starts that produced a duplicate count in the original program. Each row covers 2,001 simulated starts for the same 65 ms pause. The repair passed all three sweeps.</p>' +
      Object.entries(names)
        .map(([key, label]) => {
          const v = data.windows[key];
          return (
            '<div class="phaseRow"><span>' +
            label +
            '</span><div class="windows">' +
            v.ranges
              .map(
                ([a, b]) =>
                  '<button data-profile="' +
                  key +
                  '" data-at="' +
                  a +
                  '" title="Replay at ' +
                  a +
                  ' ms" aria-label="' +
                  label +
                  " · " +
                  a +
                  " through " +
                  (b - 1) +
                  ' ms" style="left:' +
                  (100 * a) / 2001 +
                  "%;width:" +
                  (100 * (b - a)) / 2001 +
                  '%"></button>',
              )
              .join("") +
            "</div><span>" +
            v.count +
            "</span></div>"
          );
        })
        .join("") +
      '<div class="phaseRow axis"><span>Pause start</span><div><span>0</span><span>1 s</span><span>2 s</span></div><span>Alerts</span></div><p class="note">Select a colored interval to replay its first millisecond.</p>';
    $("causes").append(pane);
    for (const btn of pane.querySelectorAll("[data-profile]"))
      btn.onclick = () => {
        const c = structuredClone(data.windows[btn.dataset.profile].base);
        c.faults = [{ kind: "pause", at: Number(btn.dataset.at), span: 65 }];
        run(c);
      };
  }
  function wireDownloads() {
    // The standalone build embeds the same files as the repository version.
    if (!globalThis.OfflineFiles) return;
    for (const a of document.querySelectorAll("a[download]")) {
      const key = a.getAttribute("href");
      if (!Object.hasOwn(OfflineFiles, key)) continue;
      const original = key;
      a.removeAttribute("href");
      a.href = "#";
      a.onclick = (e) => {
        e.preventDefault();
        const bytes = Uint8Array.from(atob(OfflineFiles[original]), (x) => x.charCodeAt(0));
        download(a.getAttribute("download") || original.split("/").pop(), bytes, "application/octet-stream");
      };
    }
  }
  function addOpticalMap() {
    const optical = data.photoeye;
    const pane = document.createElement("section");
    pane.className = "panel inner phaseMap optical";
    pane.innerHTML =
      '<div class="cueHeader"><div><h2>What the photoeye misses</h2>' +
      '<p class="note">40,020 checked pulses on study line 1215 · 15 ms scans · alternate dynamics.</p></div>' +
      '<button id="openGlint" class="primary">Open the 1 ms failure</button></div>' +
      "<p>Each column moves an optical pulse by one millisecond. Each row changes its duration. Pick a point to inspect it.</p>" +
      '<div class="opticalAxis"><span>20 ms</span><div id="eyeSurface" role="img" aria-label="Outcomes by start and width of a photoeye pulse"></div><span>1 ms</span></div>' +
      '<div class="eyeTicks" id="eyeTicks"></div>' +
      '<div class="cueLegend eyeLegend"><span><i class="eyeN"></i>No sample</span><span><i class="eyeS"></i>No early eye at scan</span>' +
      '<span><i class="eyeV"></i>Seen, no alert</span><span><i class="eyeE"></i>Empty grip</span><span><i class="eyeC"></i>Moving grip</span></div>' +
      '<div class="eyeControls"><label>Start <output id="eyeStartText"></output><input id="eyeStart" type="range" min="0" max="2000" step="1"></label>' +
      '<label>Duration <output id="eyeWidthText"></output><input id="eyeWidth" type="range" min="1" max="20" step="1"></label>' +
      '<button id="openPulse">Replay pulse</button></div>' +
      '<p id="eyeNote" role="status"></p><div class="eyeExamples"><button data-eye="114">114 ms · missed</button>' +
      '<button data-eye="120">120 ms · empty grip</button><button data-eye="268">268 ms · moving grip</button></div>';
    $("causes").append(pane);
    const selectedGlint = job.faults.length === 1 && job.faults[0].kind === "glint" ? job.faults[0] : null;
    const init =
      selectedGlint &&
      selectedGlint.span <= 20 &&
      selectedGlint.at <= 2000 &&
      same({ ...job, faults: [] }, optical.base)
        ? selectedGlint
        : { at: 268, span: 1 };
    const start = $("eyeStart"),
      width = $("eyeWidth");
    const notes = {
      N: "The pulse falls between bus reads. No sample contains it.",
      S: "The bus samples the pulse, but no scan sees an unseated part with the photoeye active.",
      V: "A scan sees the early photoeye. The original program still completes this job without a monitor alert.",
      E: "An early grip request reaches the robot before seating. The original attempts an empty grip.",
      C: "The command reaches a seated carrier with the rollers still moving. An early eye can imitate a brake failure.",
    };
    let left = 0,
      displayed = -1;
    function paint() {
      const a = Number(start.value),
        w = Number(width.value);
      // Keep a stable 401-column view while the pointer moves inside it.
      if (a < left || a > left + 400) left = Math.max(0, Math.min(1600, a - 200));
      $("eyeStartText").textContent = ms(a);
      $("eyeWidthText").textContent = ms(w);
      const k = optical.rows[w - 1][a];
      $("eyeNote").textContent =
        notes[k] +
        (a === 268 && w === 1
          ? " At 285 ms the controller still uses the 268 ms image. The carrier seated at 284 ms."
          : "");
      if (displayed !== left) {
        const paths = { N: "", S: "", V: "", E: "", C: "" };
        for (let row = 0; row < 20; row++) {
          const line = optical.rows[19 - row];
          let x = 0;
          while (x < 401) {
            const type = line[left + x];
            let end = x + 1;
            while (end < 401 && line[left + end] === type) end++;
            paths[type] += "M" + x + " " + row + "h" + (end - x) + "v1H" + x + "Z";
            x = end;
          }
        }
        $("eyeSurface").innerHTML =
          '<svg aria-hidden="true" width="100%" height="100%" viewBox="0 0 401 20" preserveAspectRatio="none" shape-rendering="crispEdges">' +
          Object.entries(paths)
            .map(([name, path]) => (path ? '<path class="eye' + name + '" d="' + path + '"/>' : ""))
            .join("") +
          '</svg><span id="eyeCursor"></span>';
        $("eyeTicks").innerHTML = [0, 100, 200, 300, 400]
          .map((x) => "<span>" + (left + x) + "</span>")
          .join("");
        displayed = left;
      }
      $("eyeCursor").style.left = ((a - left + 0.5) / 401) * 100 + "%";
      $("eyeCursor").style.top = ((20 - w + 0.5) / 20) * 100 + "%";
    }
    function pick(t, d) {
      start.value = String(t);
      width.value = String(d);
      paint();
    }
    $("eyeSurface").onclick = (e) => {
      const box = e.currentTarget.getBoundingClientRect();
      const column = Math.max(0, Math.min(400, Math.floor((401 * (e.clientX - box.left)) / box.width)));
      const row = Math.max(0, Math.min(19, Math.floor((20 * (e.clientY - box.top)) / box.height)));
      pick(left + column, 20 - row);
    };
    pane
      .querySelectorAll("[data-eye]")
      .forEach((b) => (b.onclick = () => pick(+b.dataset.eye, b.dataset.eye === "268" ? 1 : 15)));
    start.oninput = width.oninput = paint;
    $("openGlint").onclick = () => run(structuredClone(optical.incident.case));
    $("openPulse").onclick = () =>
      run({
        ...optical.base,
        faults: [{ kind: "glint", at: Number(start.value), span: Number(width.value) }],
      });
    pick(init.at, init.span);
  }

  function addRecovery() {
    const pane = document.createElement("section");
    pane.className = "panel inner phaseMap";
    pane.innerHTML =
      "<h2>Interrupt every transfer</h2>" +
      '<p class="note">Six alternating pieces, a temporary jam and delayed packets. Pause for 1 ms at the first carrying scan or the first receipt of each piece. The comparison uses the example clocks and ' +
      (job.mismatch ? "alternate" : "nominal") +
      " dynamics. Compare the receipt with the booked ID below the twin.</p>" +
      '<div class="eyeExamples"><button id="pauseCarry">Pause while carrying</button><button id="pauseReceipt">Pause on receipt</button></div>';
    if (item.project === "restart") {
      pane.innerHTML +=
        "<h3>When the final totals look right</h3>" +
        '<p class="note">Pause a two-piece order for 1 ms at 1,230 ms. The booked ID drops for one scan. Keep the same pause and remove I/O delay to see a duplicate credit. Both use nominal dynamics.</p>' +
        '<div class="eyeExamples"><button id="openReset">Replay ID reset</button><button id="zeroDelay">Remove I/O delay</button></div>';
    }
    $("causes").append(pane);
    for (const [id, window] of [
      ["pauseCarry", "carry"],
      ["pauseReceipt", "receipt"],
    ])
      $(id).onclick = () => run(CellSim.interrupted(item.variants[0], window, job.mismatch));
    if (item.project === "restart") {
      const base = { ...data.defaults, lot: "GR", faults: [{ kind: "pause", at: 1230, span: 1 }] };
      $("openReset").onclick = () => run(structuredClone(base));
      $("zeroDelay").onclick = () => run({ ...base, rx: 0, tx: 0 });
    }
  }
  function isOptical() {
    return item.project === "beam" && same(job, data.photoeye.incident.case);
  }
  function review() {
    const optical = isOptical();
    const record = optical
      ? { ...item, ...data.photoeye.incident, qualified: data.photoeye.qualified, audit: data.photoeye.audit }
      : item;
    const path = "../" + record.folder + "/";
    const local = traces.map((t) => findProblem(t));
    const diff = record.patch
      .trimEnd()
      .split("\n")
      .map(
        (l) =>
          '<span class="' +
          (l.startsWith("+") && !l.startsWith("+++")
            ? "added"
            : l.startsWith("-") && !l.startsWith("---")
              ? "removed"
              : "") +
          '">' +
          esc(l || " ") +
          "</span>",
      )
      .join("");
    const witness = record.minimized;
    const detail = witness.faults
      .map(
        (f) => f.span + " ms of " + faultNames[data.kinds.indexOf(f.kind)].toLowerCase() + " at " + ms(f.at),
      )
      .join(", ");
    const items = record.hypotheses
      .map(
        (h, i) =>
          '<button class="eventRow" data-probe="' +
          i +
          '">' +
          esc(h.intervention[0].toUpperCase() + h.intervention.slice(1)) +
          "<span>" +
          (h.same_signature ? "Persists" : h.result ? "Other failure" : "Clears") +
          " ↗</span></button>",
      )
      .join("");
    $("causes").innerHTML =
      '<div class="reviewGrid"><div><section class="panel inner"><h2>Recorded diagnosis</h2><p class="summary">' +
      esc(record.explanation) +
      '</p><p class="note">' +
      (custom && !optical
        ? "This explanation belongs to the archived example. Your edited input is shown in Replay."
        : "These interventions vary one condition of the original run. They test sensitivity within the model.") +
      "</p></section>" +
      '<section class="panel inner hypotheses"><h2>Competing explanations</h2><p class="note">Select a counterfactual to replay it.</p>' +
      items +
      "</section></div>" +
      '<div><section class="panel"><div class="panelHead"><h2>Controller edit</h2><button id="patch" class="text">' +
      icon("download") +
      "Download patch</button></div><pre>" +
      diff +
      '</pre><div class="inner"><p>' +
      esc(record.operation) +
      '.</p><p class="note">Review only. This studio cannot deploy controller changes.</p><a class="button" href="' +
      path +
      'proposed.st" download>Save proposed ST</a> <a class="button" href="../' +
      record.source +
      '" download="' +
      (record.project === "edge" ? "controller.st" : record.source.split("/").pop()) +
      '">Save original ST</a></div></section>' +
      '<section class="panel inner"><h2>Reduced replay</h2><p>Lot ' +
      witness.lot +
      " with " +
      detail +
      '.</p><p class="note">No single edge trim, interval deletion or final-piece deletion keeps this failure signature.</p><button id="mini">Run reduced case</button></section></div></div>';
    if (["restart", "edge"].includes(record.project)) addRecovery();
    if (record.project === "restart") addMap();
    if (record.project === "beam") addOpticalMap();
    $("patch").onclick = () => download(record.project + ".patch", record.patch, "text/plain");
    $("mini").onclick = () => run(structuredClone(witness));
    $("causes")
      .querySelectorAll("[data-probe]")
      .forEach((b) => (b.onclick = () => run(structuredClone(record.hypotheses[b.dataset.probe].case))));
    const finals = traces.map((t) => {
      const r = last(t);
      return r[29] + " good / " + r[30] + " reject";
    });
    const violations = traces.map((t) => CellSim.review(t).failures || "none");
    const auditURL = "../" + record.audit;
    const replayCommand =
      "python3 -m cellproof replay --project " +
      record.project +
      " --wire" +
      (optical ? " --incidents evidence/optical" : "");
    const verifyCommand = optical
      ? "python3 -m checks.verify --incidents evidence/optical --project beam --rounds 16 --seed 139531 --wire"
      : record.project === "edge"
        ? "python3 -m checks.job examples/edge.st evidence/edge --seed 1797442087"
        : "make verify";
    const results = local
      .map(
        (f, i) =>
          '<div class="verdict"><b>' +
          (i ? "Repair" : "Original") +
          "</b><span>" +
          finals[i] +
          '</span><span class="' +
          (f ? "bad" : "ok") +
          '">' +
          (f ? "Failure" : "No alert") +
          "</span></div>",
      )
      .join("");
    $("checks").innerHTML =
      '<div class="reviewGrid"><div><section class="panel inner"><h2>Local comparison</h2>' +
      results +
      '<p class="note">Local rule violations · original ' +
      violations[0] +
      " · edit " +
      violations[1] +
      ". Run the separate Python checker for acceptance.</p></section>" +
      '<section class="panel inner"><h2>Independent replay</h2><p>The checker replays recorded inputs, recomputes deposits, order, timing and counts, and runs both plant laws.</p><pre>make bootstrap tcp\n' +
      replayCommand +
      "\n" +
      verifyCommand +
      '</pre><p class="note">For a custom run, add --case and the exported JSON file to the replay command. The independent archive check uses the published inputs.</p></section></div>' +
      '<section class="panel inner"><h2>Archived repair evidence</h2><p>' +
      (custom && !optical
        ? "This result covers the library example only."
        : "The original failed. The proposed edit passed the original and reduced scenarios.") +
      "</p>" +
      '<div class="pair"><div><small>Reserved checks passed</small><strong>' +
      record.qualified +
      " / " +
      record.qualified +
      "</strong></div><div><small>Original scans</small><strong>" +
      Math.floor((1500 * record.case.lot.length + 450) / record.case.scan + 1) +
      "</strong></div></div>" +
      '<p class="note">Every reserved input is checked with nominal and alternate dynamics. Only simulated equipment is represented.</p><a class="button" href="' +
      auditURL +
      '" download="' +
      record.project +
      '-audit.json">Download audit record</a> ' +
      '<a class="button" href="../output/controller-projects.zip" download>IEC projects (.zip)</a>' +
      '<p class="note">The checker rejects incomplete work, duplicate credits, an incorrect bin, inhibited commands and missing transfer prerequisites. No certification is implied.</p></section></div>';
  }
  const inputs = [
    ["lot", "Lot (G or R)"],
    ["scan", "Scan period", 4, 25],
    ["bus", "Bus period", 2, 21],
    ["rx", "Input delay", 0, 17],
    ["tx", "Output delay", 0, 14],
    ["offset", "Bus phase", 0, 20],
    ["speed", "Belt speed (mm/s)", 550, 1500],
    ["brake", "Braking time", 3, 60],
    ["dwell", "Exposure", 10, 150],
    ["cycle", "Robot cycle", 210, 700],
  ];
  function addFault(f) {
    if ($("faults").children.length >= 8) return;
    const div = document.createElement("div");
    div.className = "faultSet";
    div.innerHTML =
      "<label>Disturbance<select>" +
      faultNames.map((txt, i) => '<option value="' + data.kinds[i] + '">' + txt + "</option>").join("") +
      "</select></label>" +
      '<label>Start<input type="number" required min="0" max="9449"></label><label>Duration<input type="number" required min="1" max="1500"></label><button type="button" aria-label="Remove disturbance" class="icon">×</button>';
    div.querySelector("select").value = f.kind;
    const [at, span] = div.querySelectorAll("input");
    at.value = f.at;
    span.value = f.span;
    div.querySelector("button").onclick = () => {
      div.remove();
      $("add").disabled = false;
    };
    $("faults").append(div);
    $("add").disabled = $("faults").children.length >= 8;
  }
  function configure() {
    stop();
    $("formError").textContent = "";
    $("fields").innerHTML = inputs
      .map(
        ([key, label, lo, hi]) =>
          "<label>" +
          label +
          '<input name="' +
          key +
          '" required ' +
          (key === "lot"
            ? 'pattern="[GR]{1,6}" maxlength="6" title="One to six G or R letters"'
            : 'type="number" min="' + lo + '" max="' + hi + '"') +
          "></label>",
      )
      .join("");
    for (const [key] of inputs) $("params").elements[key].value = job[key];
    $("mismatch").checked = !!job.mismatch;
    $("faults").replaceChildren();
    $("add").disabled = false;
    job.faults.forEach(addFault);
    $("scenario").showModal();
  }
  $("params").onsubmit = (e) => {
    e.preventDefault();
    const c = structuredClone(job);
    for (const [key] of inputs) {
      const v = $("params").elements[key].value;
      c[key] = key === "lot" ? v : Number(v);
    }
    c.mismatch = Number($("mismatch").checked);
    c.faults = [...document.querySelectorAll(".faultSet")].map((el) => {
      const [kind, at, span] = el.querySelectorAll("select,input");
      return { kind: kind.value, at: Number(at.value), span: Number(span.value) };
    });
    try {
      run(c);
      $("scenario").close();
    } catch (err) {
      $("formError").textContent =
        "Check the disturbance interval. The lot ends at " + ms(1500 * c.lot.length + 450) + ".";
    }
  };
  $("add").onclick = () =>
    addFault({ kind: "pause", at: Math.min(cursor * job.scan, 1500 * job.lot.length + 350), span: 65 });
  $("configure").onclick = configure;
  $("reset").onclick = () => choose(index);
  $("pauseHere").onclick = () => {
    configure();
    if (job.faults.length < 8)
      addFault({ kind: "pause", at: Math.min(cursor * job.scan, 1500 * job.lot.length + 385), span: 65 });
  };
  function* probes(base) {
    for (const [at, span] of [
      [1000, 65],
      [100, 105],
      [240, 198],
      [365, 90],
      [710, 131],
      [1320, 160],
    ]) {
      for (const kind of data.kinds.slice(0, 7)) yield { kind, at, span };
    }
    // Recompute transition times on this lot and these clocks, without
    // looking at the saved diagnosis or at outputs of the proposed edit.
    const rows = CellSim.replay(item.variants[0], { ...base, faults: [] }).rows;
    const times = new Set();
    for (let i = 1; i < rows.length; i++) {
      if (rows[i].slice(10, 24).some((v, n) => v !== rows[i - 1][10 + n])) {
        for (const d of [-1, 0, 1]) times.add(rows[i][0] + d * base.scan);
      }
    }
    for (const at of times)
      if (at >= 0 && at + base.scan <= 1500 * base.lot.length + 450)
        yield { kind: "pause", at, span: base.scan };
  }
  $("search").onclick = () => {
    stop();
    let tries = 0;
    for (const fault of probes(job)) {
      const c = { ...job, faults: [fault] };
      tries++;
      if (findProblem(CellSim.replay(item.variants[0], c))) {
        run(c);
        $("finding").textContent =
          explain(failure) + " Found in " + tries + (tries === 1 ? " test." : " tests.");
        return;
      }
    }
    $("finding").textContent = "No failure found in " + tries + " tests. Other disturbances remain untested.";
  };
  $("export").onclick = () =>
    tab === "importLab"
      ? importer.save()
      : tab === "restartLab"
        ? restartLab.save()
        : tab === "cameraLab"
          ? camera.save()
          : tab === "timingLab"
            ? lab.save()
            : download(
                "cellproof-" + item.project + ".json",
                JSON.stringify({
                  project: item.project,
                  scenario: job,
                  original: traces[0],
                  proposed: traces[1],
                }),
              );
  $("importSource").onclick = () => setTab("importLab");
  document.addEventListener("dragover", (e) => {
    if (e.dataTransfer?.types?.includes("Files")) e.preventDefault();
  });
  document.addEventListener("drop", async (e) => {
    const file = e.dataTransfer?.files[0];
    if (!file) return;
    e.preventDefault();
    if (e.target.closest?.("#ticketResults") && /\.(st|txt)$/i.test(file.name)) {
      await importer.check(file);
      return;
    }
    setTab("importLab");
    await importer.open(file);
  });
  $("importJob").onclick = () => {
    stop();
    $("file").click();
  };
  $("file").onchange = async (e) => {
    try {
      const file = e.target.files[0];
      if (!file) return;
      if (/\.(st|txt|html?)$/i.test(file.name)) {
        setTab("importLab");
        await importer.open(file);
        return;
      }
      if (file.size > 5e6) throw new Error("Choose a scenario smaller than 5 MB.");
      const doc = JSON.parse(await file.text()),
        src = doc.scenario || doc.case || doc;
      const n = cases.findIndex((c) => c.project === doc.project);
      if (["cellproof.signals.v1", "cellproof.ticket.v1"].includes(doc.format)) {
        setTab("importLab");
        await importer.load(doc);
        return;
      }
      if (doc.format === "cellproof.restart.v1") {
        setTab("restartLab");
        restartLab.load(doc);
        return;
      }
      if (doc.format === "cellproof.camera.v1") {
        const verified = CellCamera.restore(doc);
        choose(cases.findIndex((entry) => entry.project === verified.design));
        setTab("cameraLab");
        camera.select(verified);
        return;
      }
      if (doc.format === "cellproof.replay.v1") {
        if (n < 0) throw new Error("Unknown controller");
        const next = CellLab.restore(cases[n], doc);
        choose(n);
        setTab("timingLab");
        lab.applySource(next);
        return;
      }
      if (doc.project !== undefined && n < 0) throw new Error("Unknown program");
      const target = n < 0 ? index : n;
      if (Object.keys(src).some((k) => !(k in data.defaults))) throw new Error("Unknown scenario field");
      const c = structuredClone(data.defaults);
      for (const k of Object.keys(c)) if (k in src) c[k] = src[k];
      if (
        !Array.isArray(c.faults) ||
        typeof c.lot !== "string" ||
        c.faults.some((f) => Object.keys(f).sort().join() !== "at,kind,span")
      )
        throw new Error("Invalid job");
      CellSim.replay(cases[target].variants[0], c);
      choose(target);
      run(c);
    } catch (err) {
      $("error").hidden = false;
      $("error").textContent =
        "Cannot verify this file. Check the project, timing, work order and any saved comparison.";
    } finally {
      e.target.value = "";
    }
  };
  $("incidentList").innerHTML = cases
    .map((d, i) => '<button data-i="' + i + '">' + icon(d.project) + labels[i] + "</button>")
    .join("");
  $("incidentList")
    .querySelectorAll("button")
    .forEach((b) => (b.onclick = () => choose(+b.dataset.i)));
  $("incidentMobile").innerHTML = labels
    .map((l, i) => '<option value="' + i + '">' + l + "</option>")
    .join("");
  $("incidentMobile").onchange = (e) => choose(+e.target.value);
  document.querySelectorAll("[data-close]").forEach((b) => (b.onclick = () => b.closest("dialog").close()));
  document.querySelectorAll("[data-tab]").forEach((b) => (b.onclick = () => setTab(b.dataset.tab)));
  $("before").onclick = () => selectMode(0);
  $("after").onclick = () => selectMode(1);
  $("turn").onclick = () => {
    angle = angle > 0 ? -0.66 : 0.58;
    seek(cursor);
  };
  $("prev").onclick = () => {
    stop();
    seek(cursor - 1);
  };
  $("next").onclick = () => {
    stop();
    seek(cursor + 1);
  };
  $("play").onclick = play;
  $("jump").onclick = () => {
    stop();
    if (failure) seek(Math.ceil(failure.ms / job.scan));
  };
  $("scrub").oninput = (e) => {
    stop();
    seek(+e.target.value);
  };
  $("waves").onclick = (e) => {
    stop();
    const r = e.target.getBoundingClientRect(),
      l = r.width < 460 ? 78 : 109;
    seek(((e.clientX - r.left - l) / (r.width - 9 - l)) * visible);
  };
  $("viewAll").onclick = () => {
    stop();
    $("eventList").innerHTML = logHTML(0, log.length, -1);
    $("events").showModal();
  };
  for (const id of ["eventList", "log"])
    $(id).onclick = (e) => {
      const target = e.target.closest("[data-time]");
      if (!target) return;
      stop();
      $("events").close();
      seek(Math.ceil(Number(target.dataset.time) / job.scan));
    };
  window.addEventListener("keydown", (e) => {
    if (
      tab !== "replay" ||
      document.querySelector("dialog[open]") ||
      e.target.matches("select,input,button,a")
    )
      return;
    if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
      e.preventDefault();
      stop();
      seek(cursor + (e.key === "ArrowRight" ? 1 : -1));
    }
    if (e.code === "Space") {
      e.preventDefault();
      play();
    }
  });
  new ResizeObserver(() => seek(cursor)).observe($("cell"));
  document.fonts.ready.then(() => seek(cursor));
  choose(0);
})();
