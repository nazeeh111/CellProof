# Post-study timing controls

These records come from the synthetic [FirstCycle](../../examples/independent/startup/FirstCycle/FirstCycle.st) function block. They test specific weaknesses of successive regression checks. No prevalence estimate follows. The timing search and repair checks have separate denominators. The same simulated jobs can appear in several panels.

[How to reproduce and read the maps](../../docs/return-window.md) · [Summary](summary.json) · [Archive checker](../../checks/return_results.py) · [Raw replay driver](../../experiments/return_window.py)

| Files | What they record |
|---|---|
| `earlier/*` | The [previous public checker](https://github.com/nazeeh111/CellProof/commit/97c723688e53c63d987e9bbd898e0c4644177ebb) accepted the seven-scan edit on both regressions. Both native runs used seed 1905687963 for the same 352 additional comparisons. Their identical raw file is stored once. |
| `sparse*` | The short order search missed the exactly-five-scan error across all 124 orders. Its native reproduction checked all 992 disturbances. |
| `search*` | The broader search found a pause of 37 ms on GGGRG. The log contains per-window simulation and placement counts. The native reproduction independently traversed the first 76,317 intervals. The case and wire readback include the reduction. |
| `{pause,link}-{shifted,isolated,engineer,proposed}.jsonl.gz` | All 2,133 integer intervals for that trigger on GGGRG, in increasing start and then duration. Each row includes the first eligible credit, published ID, return, deadline, reported and physical counts and both functional outcomes. |
| `{pause,link}-{shifted,isolated,combined}-{native.json.gz,node.json}` | Native and single-file verdicts for three deliberately incorrect changes. The filename prefix identifies the starting regression. Both interruption types run on that order. Only the combined edit reaches the additional-order check, where it fails on GGGRR. |
| `{pause,link}-follow-up.json.gz` | Reduced failures in the seven-scan edit at the recorded start. These are new regressions whose source is the rejected edit. |

The [shifted edit](../../tests/fixtures/shifted-fix.st) needs at least seven inhibited scans. The [isolated variant](../../tests/fixtures/isolated-fault.st) requires exactly five. The [combined edit](../../tests/fixtures/grade-delay.st) requires both a reject on the current receipt and at least seven inhibited scans. All three retain the earlier condition on the fourth grade. The [hand edit](../../examples/independent/startup/FirstCycle/engineer.st) and [proposed edit](../../evidence/orders/pause/proposed.st) have different source bytes and identical recorded outcomes.

The original-order runs are also stored as interval bands in [pause](../../evidence/orders/pause/windows.json) and [link](../../evidence/orders/link/windows.json). Each band contains the inclusive low and high durations, the original outcome and the edit outcome. Each [additional-order row](../../evidence/orders/pause/crossed.json) gives the release, first eligible scan, return bound and number of intervals per trigger. Both complete edits cover 132,246 placements on the other 31 orders, plus 4,266 on the recorded order. The native reader checks every placement. It stops a failed additional-order run at the first rejection. Individual scan histories can be reconstructed from the controllers, signal map, job and recorded interval.

Run these from the project root. `make return-demo` checks the archive and browser-side search. The native targets also need the documented MATIEC and loopback build tools.

~~~sh
make return-demo
make return-checks
make order-checks
python3 -m experiments.return_window --compare --fresh
~~~

`--fresh` repeats even identical audits. Add `--out out/my-window` to keep newly generated rows. The writer refuses to overwrite existing traces. Reproducing the earlier positive verdict requires the pinned previous version and the current seven-scan fixture. The current checker must reject it.
