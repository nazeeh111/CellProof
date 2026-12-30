# Trace a wrong credit in your own Structured Text

Save [CellProof.html](../output/CellProof.html) and open it locally. The studio needs a modern browser with WebAssembly. No server, device connection, package installation or account is required for the browser workflow.

## One file and one map

1. Choose **Import ST**, drop a file on the studio or paste a block under **My controller**. Import one cyclic sorting program or function block. The original file stays unchanged. File import preserves UTF-8 bytes, including a leading byte-order mark and CRLF line endings. Pasting uses the text the browser supplies. The native checker keeps an exact copy. When necessary it gives the pinned compiler a second copy with the UTF-8 signature omitted and double-slash remarks replaced by spaces. Statements, line numbers and the original file stay unchanged.
2. Review the suggested signals. For unfamiliar names, [**Infer from behavior**](mapping.md) can narrow the options from compiled first scans and show when plausible credited ID fields disagree. Choose a declared port for each required role, check active-low contacts and set any unused explicit inputs to zero or one. Choose the actual credited ID, including a local state field if that is what the application observes. **Test remaining choices** can try up to 192 compatible bindings against two simulated jobs. It offers only choices common to every passing binding. You decide whether to use them. Passing two jobs cannot prove the meaning of the wires.
3. Choose **Save map**. The file records identifiers, IEC types, directions through the role names, inversion flags and tied inputs. **Adapter C** exports the wrapper for native compilation. On a compatible revision the binding is reused. A saved map can also be loaded into another session. The export embeds the map for checking future fixes.
4. Enter an order of two to six grades. If you don't know which order triggers the fault, choose [**Find a failing order**](orders.md) to screen up to 124 orders at the final receipt. G means good and R means reject. Adjust the scan and bus periods or expand **Motion, network and phase**. **Find wrong credit** first checks an undisturbed job. A failed healthy job is a reason to check the mapping and program. A bounded search with no hit is inconclusive.
5. Choose the physical release, bus sample or credit to inspect a scan. A click on a recorded definition selects its scan. **Test other explanations** reports branch interventions. **Check my .st file** tests your own change. **Edit a copy** is a scratch editor. A source proposed by the studio is a candidate for human review.
6. Choose **Export regression**. Give the HTML file to a colleague who is authorized to see the controller source. It includes the original program, map, twin, comparison and failing input tape. Opening the export reproduces the failure before any replacement program can pass. It can also export a Node test for continuous integration. No private input is sent to this repository or retained in browser storage by the application.

A standalone example is the quickest way to see the check. Open the files locally, since a source browser may show HTML as text.

| Example and input | Regression | Independent check |
|---|---|---|
| [ParcelStation](../examples/independent/ParcelStation.st), a reordered function block with INT ports | [Pause](../output/regressions/ParcelStation-pause.html) · [Node](../output/regressions/ParcelStation-pause.mjs) | [MATIEC](../results/imported/ParcelStation-native.json) · [additional cases](../results/imported/ParcelStation-challenge.json) |
| [SortLane](../examples/independent/SortLane.st), a PROGRAM with a separate display cursor | [Delayed receipt](../output/regressions/SortLane-link.html) · [Node](../output/regressions/SortLane-link.mjs) | [MATIEC](../results/imported/SortLane-native.json) · [additional cases](../results/imported/SortLane-challenge.json) |
| [Weiche](../examples/independent/Weiche.st), a timer, a rising edge and an internal booking field | [Pause](../output/regressions/Weiche-pause.html) · [Node](../output/regressions/Weiche-pause.mjs) · [map](../examples/independent/Weiche-signals.json) | [MATIEC](../results/imported/Weiche-native.json) · [additional cases](../results/imported/Weiche-challenge.json) |

These programs were written for this project. They use different structures and naming conventions from the eight library examples. No outside factory code or field measurements are represented.

## What the interface means

A scan receives an input image and publishes nine words. It starts with empty counts and consecutive tickets starting at 1. A receipt persists until the next physical release. Its grade comes from the receiving tray. A fresh permitted scan must credit every newly visible release once. A stale or inhibited scan must hold the booking and withdraw motion requests. The detailed [contract](../checks/contract.json) applies through the entire idle tail.

| Binding | Meaning |
|---|---|
| permit, valid | Local permission, then sampled bus freshness. Both are positive logic after any inversion. |
| beam, seated, moving | Photoeye, part at the stop and belt moving |
| image, reject | Inspection ready and inspection grade |
| drive_ok, jammed, arm_ok, busy | Drive readiness, obstruction, robot readiness and transfer in progress |
| receipt_reject, part, receipt | Last actual tray, present ticket and last released ticket |
| conveyor, servo, pick, divert | Commands for belt, robot enable, grip and reject routing |
| ticket | ID requested for grip |
| good, scrap, booked | Two cumulative tray counts and the ID credited on this scan |
| phase | Idle is integer 5 or a mapped true BOOL. Other phase codes are retained for comparison. |

The first twelve input roles and four command roles are Boolean. Other IDs and counts are integer fields. Unused plant signals can be omitted. A declared VAR_INPUT must be connected or explicitly tied off. All outputs must be supplied by the program. A written local variable can serve as an observation, including the booking field of a function block. A PROGRAM using ordinary VAR for a process image may also supply unassigned symbolic input fields. A private function-block local is never driven as an input. Changing a mapped field's type or direction, assigning the same port twice, or omitting the credited ID stops the test. Totals alone cannot show which item the controller booked. An engineer must establish what the chosen field actually means.

The [browser compiler](../studio/structured.js) implements a bounded subset for a single symbolic PROGRAM or FUNCTION_BLOCK. It emits a fresh WebAssembly instance with persistent variables across scans and a fresh instance per job. Supported forms include BOOL, 8–32 bit integer and bit-string scalars, millisecond TIME, literal initializers, local constants, IF, CASE, FOR, WHILE, RETURN, common integer operations and conversions, SEL, MIN, MAX, LIMIT, ABS, R_TRIG, F_TRIG, SR, RS, TON, TOF, TP, CTU and CTD. Use in-range arithmetic, one task and meaningful scalar observations. There are limits of 256 KiB of UTF-8 source, 24,000 tokens, 512 scalar fields including temporaries and block state, and 256 loop iterations per scan. Vendor dialects, hardware addresses, arrays, strings, user-defined subprograms, floating point, asynchronous tasks and full IEC conformance are outside this compiler. The host implements no physical I/O. Use the native comparison to detect semantic drift.

## How the diagnosis is tested

**Causal order.** In the unchanged [C twin](../native/twin.c) a pending output can arrive, then the bus samples, frames arrive, a task may execute, and finally the plant advances. A deposit on millisecond t first enters a sample strictly after t. A scan at time s reading an image of age a can therefore see releases before s − a. The direct permit is independent of the bus. A link interval suppresses new acquisitions. It does not invent a delayed ID or modify a counter.

**Identity.** A successful search requires a healthy control, the correct receiver entry, an increment for the true tray, a different positive credited ID, matching final physical and reported counts and timely robot return. The first booking discrepancy must be that wrong ID. The accounting check runs every scan. In the SortLane example both totals and the final credited ID agree. A one-scan discrepancy remains at 1,270 ms.

**Reduction.** Preserve the disturbance kind, released ID, credited ID and every grade through the later of those IDs. Remove pieces or shorten the interval while the same error persists. Recheck interval removal, one-piece deletions and 1 ms edge trims. For a pause, test every shorter subinterval. For link loss, test every shorter integer interval starting after the same release and no later than the first observed clean sample of that receipt. A later start cannot suppress that sample. This is local minimality within stated neighborhoods. Changing clocks, rewriting the lot or moving a pause to another phase may yield other examples.

**Executed statements.** A second WebAssembly instance has its own memory. It observes expression reads, assignments and selected predicates on the exact tape. It must reproduce every output of the ordinary instance. The view follows executed definitions, stopping at input samples or unexpanded state such as timer outputs. Expression use alone cannot prove causation. The checker reverses up to six individual enclosing IF or SEL decisions once, each from fresh state. A successful intervention has to correct every credited ID while preserving all other outputs on the complete input sequence. This offline experiment never forces a physical output. It does not establish a unique explanation.

**Internal values.** The [two-way comparison](state.md) exchanges private values between the healthy and interrupted runs right before each first eligible credit. A timer input may have no effect when the associated edge is missing. The comparison therefore tests combinations and preserves tied explanations. It operates only on copies of the recordings. The native checker can reproduce these trials using the unchanged trusted ST file.

**Repair.** At up to six executed definitions, try replacing a numeric expression with the bound receipt, converting type when needed. The edit is a normal unified diff against the source named after its block. A proposal must pass all seven requirements, use the exact original inputs, change an output, and leave the original physical trajectory, commands and phase intact. A missing suitable edit produces an abstention. The self-contained checker and the [separate native checker](../checks/dropin.py) also run other orders, both triggers and changed clocks on both laws. The native checker rebuilds its adapter from the chosen source, verifies the MATIEC declarations, interprets the JSON as data and rechecks the original job and reduction.

**Timing transfer.** Preserve the original pulse at its absolute time, then try aligning it to the corresponding healthy receipt scan or sample. The third trial changes duration if needed. For link loss, with deposit time d, period p and minimum input latency r, let s be the first scan strictly after d + 42 ms. Block sampling from d + 1 through s − r inclusive. At s every available image is then too old. For a multi-scan pause, round the elapsed time between the first and last inhibited scans up to a whole number of new periods, then add one millisecond. This accommodates timers that need elapsed time as well as an edge. The schedule always comes from the healthy original. The proposed change cannot move its own test.

## Run without the browser

The exported Node test needs Node 18 or later, without package installation or a repository checkout. For example, run these commands from the repository root using the shipped copy.

~~~sh
node output/regressions/SortLane-link.mjs --baseline
node output/regressions/SortLane-link.mjs examples/independent/SortLane.st
node output/regressions/SortLane-link.mjs examples/independent/SortLaneFixed.st
~~~

The middle command should return 1. Exit 0 means the requested baseline reproduced or the supplied edit passed. Exit 2 indicates a failed test setup. The [reviewable CLI](../tools/regression.mjs) can also work directly from source in a checkout.

~~~sh
node tools/regression.mjs map examples/independent/ParcelStation.st
node tools/regression.mjs find examples/independent/Weiche.st out/my-order \
  --map examples/independent/Weiche-signals.json --lot GRGRR --kind pause
node tools/regression.mjs check out/my-order/record.json out/my-order/proposed.st
~~~

Use a new directory. Map writes suggested JSON to standard output and prints declarations on standard error. The optional `--job` takes [line parameters](model.md). Search supplies its own disturbances. Test JSON and the portable HTML include full source. Treat executable downloads like any other code. The repository CLI reads the HTML payload without executing its scripts.

To cross-check a **trusted local** controller natively with MATIEC and isolated Modbus TCP, use a checkout with the [build prerequisites](build.md). Native compilation may execute arbitrary code and is only for source you trust. The original must match the recording byte for byte.

~~~sh
make bootstrap tcp
python3 -m checks.dropin output/regressions/SortLane-link.html \
  --original examples/independent/SortLane.st \
  --fix examples/independent/SortLaneFixed.st --wire
~~~

Use `--challenge-seed` with a fresh integer for further draws. The 352 paired checks include 76 reserved scenarios, 252 disturbed last receipts and 24 transfers to a separately implemented plant. The 252 disturbances overlap with the extended default order sweep. Do not add the counts as if independent. Use `make ticket-demo` to check the examples, `make ticket-exports` for byte reproduction and `make ticket-checks` to rerun the archived native challenge.

## Changing grades at the same timing

Every new regression compares the reduced case with all grade sequences of that length. The comparison reports a different timing separately from an actual pass. For acceptance, the checker tests all sequences at the recorded initial and reduced lengths, under both the corresponding pulse and an undisturbed control. It removes duplicate jobs and preserves movement, phase, commands and replayed inputs for each case. This check follows the timing panel and 504 standard order checks. It also runs in exported Node files and the native checker.

The [return timing grid](return-window.md) then checks both interruption types across the complete set of grades at the reduced length. If the quick search misses a brief error, use **Sweep return timings**. Select **Include all orders** when you do not know the sequence. The status reports tested placements and actual simulations separately. Use **Reduce this failure** on a rejected credit to save a test against that edit.

A [late-credit example](orders.md) passed the earlier panels yet failed when a single grade changed. To update an older export, open its HTML or JSON in the current studio and export it again. Existing files are self-contained and do not update themselves.

## What the tests missed

The [initial protocol](../experiments/import-protocol.md) froze the proposed programs before drawing the [seed](../results/imported/frozen.json). The original controllers each passed all 76 reserved scenarios. The targeted cases produced 276, 276 and 264 failures with correct final tray counts. The proposed edits passed all 1,056 comparisons with unchanged motion and matching closed-loop and recorded-input outputs. The [raw results](../results/imported) are gzip-compressed JSON lines. No operational probability is implied.

Two problems were exposed after the first run.

- A [deliberately incorrect fifth-credit edit](../tests/ticket_controls.mjs) passed all 150 visible trials. The test now requires 504 additional runs for candidates that pass the timing panel, covering all 126 orders on two laws, clean and with the final receipt challenged. The bad edit fails 384. The [old verdict](../results/imported/controls.json) remains available. The checker also rejects a stopped program and a change limited to the demonstrated ID.
- Deleting an earlier item could keep ID numbers while changing their grades. Earlier records are [preserved separately](../results/imported/first-pass). The original timed case reduced to GRR. Its stronger replay retains GRG and verifies all 65 shorter pause subintervals. The source edits, maps, independent challenge inputs and their outcomes did not change.

These examples establish bounded functional behavior in simulation. No controller has authority over a live line, and no result is a physical safety or certification claim.
