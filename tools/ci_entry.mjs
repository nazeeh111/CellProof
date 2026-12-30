/* Bundled after the compiler, receipt checker and base64 fixture. */
import { readFileSync, statSync } from "node:fs";

try {
  if (process.argv.length !== 3)
    throw Error("Run node regression.mjs my-fix.st or node regression.mjs --baseline");
  const doc = await CellTrial.reproduce(
    JSON.parse(Buffer.from("REPLACE_CI_DATA", "base64").toString("utf8")),
  );
  const input = process.argv[2];
  if (input === "--baseline") {
    console.log(JSON.stringify({ reproduced: doc.signature, scans: doc.original.rows.length }));
  } else {
    if (statSync(input).size > 262144) throw Error("Expected a single ST unit up to 256 KiB.");
    const source = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(
      readFileSync(input),
    );
    const r = CellTrial.verify(doc, source);
    console.log(
      JSON.stringify({
        accepted: r.accepted,
        passed: r.passed,
        total: r.total,
        order_checks: r.orders ? { passed: r.orders.passed, total: r.orders.total } : null,
        grade_checks: r.grades ? { passed: r.grades.passed, total: r.grades.total } : null,
        other_orders: r.crossed ? { checked: r.crossed.checked, complete: r.crossed.complete } : null,
        return_windows: r.windows
          ? Object.fromEntries(
              Object.entries(r.windows).map(([kind, g]) => [
                kind,
                {
                  passed: g.passed,
                  total: g.total,
                  remaining_wrong: g.remaining_wrong,
                  regressions: g.regressions,
                  at_recorded_start: g.at_recorded_start,
                },
              ]),
            )
          : null,
        original: doc.signature,
        correction: r.trigger,
        motion_unchanged: r.motion,
        first_change_ms: r.changed[0] ?? null,
        first_failure:
          r.tests.find((test) => !test.passed) ??
          r.orders?.first ??
          r.grades?.first ??
          Object.values(r.windows || {}).find((g) => g.first)?.first ??
          r.crossed?.first ??
          null,
      }),
    );
    if (!r.accepted) process.exitCode = 1;
  }
} catch (error) {
  console.error(error.message);
  process.exitCode = 2;
}
