# Evidence for the fifth-ticket failure

See the [engineer walkthrough](../../docs/orders.md), [unmodified inputs](../../examples/independent/startup), [recordings and patches](../../evidence/orders), [portable tests](../../output/orders) and [summary](summary.json). The inputs and outcomes are synthetic. All execution is offline.

## What was observed

The [initial snapshot](../../examples/independent/startup/freeze.json) records the controller files, hand edits, terminal list, parameters and forecasts. The two related programs share a five-position fallback. FirstCycle waits for one startup scan and Drawbridge acts immediately. The initial forecast overlooked two Boolean command aliases. See the [unfiltered mapping result](first-pass/Drawbridge.json.gz), [cold failure](first-pass/FirstCycle.txt) and [one empty scan](FirstCycle-startup.json.gz). The first-pass archive preserves evidence from revision `9b97b3c5c9602e3c95a14aea5a1b60ecdae57879`. No industrial files or samples were used.

The new search swept final receipts until a first match. It started with a different four-piece order from the six-piece timing experiment in the initial snapshot. The search log covers all of its controls and disturbances up to selection. Its trigger can be earlier or wider than the reduced regression. The [pause](pause-screen.json) and [link](link-screen.json) summaries bind each log to a separate native replay.

The [incomplete edit](../../tests/fixtures/narrow-fix.st) is a deliberate test of acceptance. It was constructed after discovery. The [old Node verdicts](first-pass) and native pause report preserve the false pass. The upgraded checker rejects it. A corrected expression and a separate hand edit pass. A successful simulation authorizes no deployment.

## Reading the files

- Each `*-node.json` combines the portable results for the incomplete edit and the hand edit. Each `*-screen.json` summarizes the independent reproduction of the order selection and reduced trace.
- The `*-narrow.json.gz`, `*-engineer.json.gz` and `*-proposed.json.gz` files are compressed native reports. Each includes the same exposure, credited IDs, input and output checks, Modbus packet counts and the full timing, standard order and crossed grade results. A verdict requires all applicable panels.
- `Drawbridge.jsonl.gz` and `FirstCycle.jsonl.gz` hold 352 additional paired trials each. The associated `*-challenge.json` files include the digests and per-panel outcomes. Both runs used seed 1905687963. The order sweep overlaps the default checks. These trials reuse one logic family and should not be pooled as independent samples.
- The word `***R*` denotes all five-piece orders with a reject at position four. The [comparison](../../evidence/orders/link/grade-context.json) gives all 32 outcomes. This condition describes the reduced job at its recorded clocks.

Each native verdict runs in a fresh process, matching its original recording. Reusing a process carries the lwIP timer phase forward. It can change acknowledgement packet counts even when all 1,768 request and response transactions match. The verifier compares the complete packet statistics and report for each fresh run.

Run `make order-checks` with the [build prerequisites](../../docs/build.md) for the current checks. Run `python3 -m checks.order_results` to audit the saved results without compilation. The archived first-pass checker is historical. Its source can be inspected at the revision above. Run the current checker on the original regression before relying on a new edit.
