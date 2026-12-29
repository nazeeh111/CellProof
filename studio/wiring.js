/* Optional ambiguity check. Only unresolved ports are permuted and no
 * simulation can silently select a binding for an engineer. */
(() => {
  "use strict";
  const copy = (m) => JSON.parse(JSON.stringify(m));
  const cap = 192;
  function choices(block, current) {
    const available = CellAdapter.roles.filter((r) => !current.signals[r.key]);
    const used = new Set(
      [...Object.values(current.signals).map((p) => p.name), ...Object.keys(current.constants)].map((n) =>
        n.toUpperCase(),
      ),
    );
    const missing = block.ports.filter((v) => v.scope === "VAR_INPUT" && !used.has(v.key));
    const open = available.filter((r) => r.out);
    const outs = block.ports.filter((v) => v.scope === "VAR_OUTPUT" && v.written && !used.has(v.key));
    const domains = [
      ...missing.map((v) =>
        available.filter((r) => !r.out && CellAdapter.canBind(v, r)).map((r) => ({ v, r })),
      ),
      ...open.map((r) => outs.filter((v) => CellAdapter.canBind(v, r)).map((v) => ({ v, r }))),
    ].sort((a, b) => a.length - b.length);
    if (
      !domains.length ||
      domains.some((a) => !a.length) ||
      missing.length > available.length - open.length ||
      open.length > outs.length
    )
      return [];
    if (domains.length > 8) return null;
    const answers = [],
      taken = new Set();
    const trial = copy(current);
    let visits = 0;
    function visit(i) {
      visits++;
      if (i === domains.length) {
        answers.push(copy(trial));
        return;
      }
      for (const { v, r } of domains[i]) {
        if (trial.signals[r.key] || taken.has(v.key)) continue;
        taken.add(v.key);
        for (const invert of v.type === "BOOL" ? [false, true] : [false]) {
          CellAdapter.connect(trial, r, v, invert);
          visit(i + 1);
          if (answers.length > cap || visits > 5000) return;
        }
        delete trial.signals[r.key];
        taken.delete(v.key);
      }
    }
    visit(0);
    return answers.length > cap || visits > 5000 ? null : answers;
  }
  async function probe(block, current, progress = () => {}) {
    const candidates = choices(block, current);
    if (!candidates)
      throw Error("Too many possibilities. Assign more signals before testing the remaining choices.");
    if (!candidates.length)
      throw Error("Select missing outputs or bind unused inputs to constants before testing choices.");
    const passing = [];
    const jobs = [
      { ...CellData.defaults, lot: "GR" },
      {
        ...CellData.defaults,
        lot: "RRG",
        mismatch: 1,
        faults: [
          { kind: "pause", at: 121, span: 23 },
          { kind: "jam", at: 31, span: 35 },
          { kind: "arm", at: 290, span: 41 },
          { kind: "glint", at: 58, span: 22 },
        ],
      },
    ];
    for (const [i, map] of candidates.entries()) {
      const links = CellAdapter.bind(block, map);
      const module = CellST.compile(block, links, 10);
      if (jobs.every((job) => !CellSim.custom(module, job, false).audit.failures)) passing.push(map);
      if (i % 8 === 7) await progress(i + 1, candidates.length);
    }
    const common = [];
    if (passing.length)
      for (const r of CellAdapter.roles) {
        if (current.signals[r.key]) continue;
        const link = passing[0].signals[r.key];
        if (link && passing.every((m) => JSON.stringify(m.signals[r.key]) === JSON.stringify(link)))
          common.push({ r, link });
      }
    return { tried: candidates.length, passed: passing.length, common };
  }
  globalThis.CellWiring = Object.freeze({ probe, choices });
})();
