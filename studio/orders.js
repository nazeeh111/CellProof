/* Search unknown production orders at the final physical receipt.
 * The screen proposes a starting order for the ordinary search. Every
 * portable regression still reproduces the ordinary reduction from scratch. */
(() => {
  "use strict";
  function* lots() {
    for (let length = 2; length <= 6; length++)
      for (let pattern = 0; pattern < 1 << length; pattern++)
        yield pattern.toString(2).padStart(length, "0").replaceAll("0", "G").replaceAll("1", "R");
  }
  function* tests(c, claim, kind) {
    if (kind !== "link")
      for (const span of new Set([1, c.scan, c.scan * 2 + 1, 65]))
        yield { kind: "pause", at: claim.at, span };
    if (kind !== "pause")
      for (const span of new Set([1, c.bus + c.scan, 42 + c.scan + c.bus, 85]))
        yield { kind: "link", at: claim.deposit + 1, span };
  }
  async function search(plc, options = {}, update = () => {}) {
    const kind = options.kind ?? "either";
    if (!["either", "pause", "link"].includes(kind)) throw Error("Choose a supported disturbance.");
    const settings = { ...CellData.defaults, ...options.job };
    if (Object.keys(settings).some((k) => !Object.hasOwn(CellData.defaults, k)))
      throw Error("Unknown line parameter.");
    delete settings.lot;
    delete settings.faults;
    const log = {
      format: "cellproof.orders.v1",
      settings,
      kind,
      healthy: 0,
      disturbances: 0,
      orders: [],
      hit: null,
    };
    const checked = () => log.orders.length + log.disturbances;
    for (const lot of lots()) {
      const job = { ...settings, lot, faults: [] };
      const normal = CellTrial.evaluate(plc, job);
      const row = { lot, healthy: normal.pass, tests: [] };
      log.orders.push(row);
      if (normal.pass) {
        log.healthy++;
        const claim = normal.ledger.claims.at(-1);
        if (!claim || claim.ticket !== lot.length) throw Error("Missing final receipt on the control.");
        row.release = claim.deposit;
        row.visible = claim.at;
        for (const f of tests(job, claim, kind)) {
          if (f.at + f.span > normal.trace.rows.at(-1)[0]) continue;
          const disturbed = CellTrial.evaluate(plc, { ...job, faults: [f] });
          const witness = CellTrial.hit(normal, disturbed);
          row.tests.push({ ...f, passed: disturbed.pass });
          log.disturbances++;
          if (witness && witness.ticket === claim.ticket) {
            log.hit = { lot, ...witness };
            // The full search can discover an earlier credit on this order.
            // Its own trigger and reduction remain separate from the screen.
            const doc = await CellTrial.search(plc, { job, kind: f.kind }, update);
            return { log, doc };
          }
        }
      }
      await update({ step: "orders", lot, orders: log.orders.length, simulations: checked() });
    }
    return { log, doc: null };
  }
  function describe(log) {
    const skipped = log.orders.length - log.healthy;
    const checks =
      log.orders.length +
      " orders tried · " +
      log.disturbances +
      " timing tests · " +
      skipped +
      " failed controls. ";
    return (
      checks +
      (log.hit
        ? "Found " +
          log.hit.lot +
          " at ticket #" +
          log.hit.ticket +
          ". The regression repeats the full search on this order."
        : "No matching last-receipt error in the tested windows. Other timings and earlier receipts remain open.")
    );
  }
  globalThis.CellOrders = Object.freeze({ search, describe, lots });
})();
