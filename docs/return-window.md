# Did the fix just move the fault?

A pause of 54 ms passes. Make it **55 ms** and the edited program credits workpiece 4 again when workpiece 5 lands. Both trays and both final counters still read four good, one reject. Even the last ID is correct by the next scan. The first error lasts nine milliseconds.

[Open the offline studio](../output/CellProof.html) · [Standalone pause test](../output/orders/FirstCycle-pause.html) · [Standalone link test](../output/orders/FirstCycle-link.html) · [Individual native results](../results/return-window) · [Method and figure, pages 10–11](../output/pdf/receipt-attribution.pdf)

## Reproduce it in the studio

1. Choose **Import ST → Unknown work order**. The studio finds GGGRG. G means good and R means reject. The original program credits the previous ticket after at least three inhibited scans.
2. Choose **Check my .st file** and select [the seven-scan edit](../tests/fixtures/shifted-fix.st). It raises the threshold from three to seven. The recorded 19 ms pause now passes. So do the original timing, order and grade panels. The timing map rejects the edit.
3. Select **Pause** and **First rejection**. Read the adjacent replays. The extra millisecond inhibits the scan at 3,879 ms. The next eligible scan at 3,888 ms posts ticket 4 for ticket 5. Move one millisecond left and right, or choose a different start row. The studio runs the selected job and its shorter neighbor again.
4. Choose **Reduce this failure** and then **Trace the failed edit**. The monitored output W924 receives `IndexWord - 38` on line 51. IndexWord is 42. The fresh input W301 is 5. Save the follow-up test with the original regression. The follow-up embeds your edited source and the frozen map. Keep private files local.
5. Try the [hand edit](../examples/independent/startup/FirstCycle/engineer.st) or the [one-line proposal](../evidence/orders/pause/controller.patch). Both pass the original replay and the full 136,512-placement experiment. Choose **Inspect order** to compare the actual credits for another grade sequence.

To reproduce the packet-loss boundary, open the standalone link test and load the seven-scan edit. The recorded link gap starts at 3,819 ms. At width 76 the image sampled at 3,895 ms is available. At 77 it is withheld. The first eligible receipt moves from 3,906 to 3,915 ms. The altered program posts 4. The physical release remains at 3,807 ms.

Both triggers are checked regardless of which test you open. The two cases have different recorded starts. **First rejection** prefers the smallest rejecting width at that start. **Shortest rejection**, when different, picks the smallest rejecting width in the map, breaking ties by earliest start. The color of each band describes the two versions on the same placement. A green band is a failure corrected by the edit. The table and keyboard controls expose the exact results without relying on color.

## When both order and timing are unknown

Drop in the [five-scan controller](../tests/fixtures/isolated-fault.st) and load the [reviewed map](../examples/independent/startup/FirstCycle/map.json). Use the [line settings](../examples/independent/startup/order.json), also available by starting with **Unknown work order** and replacing its source. Set the initial order to GRGR and the trigger to **Either fault**. The file has opaque terminals. No signal names are guessed. See the [connection guide](orders.md) for deriving the map from behavior.

**Find a failing order** is a quick screen. It tries 992 disturbances across 124 healthy orders and misses this fault. Select **Include all orders** and choose **Sweep return timings**. The sweep tries the last receipt of each order from length two to six, visiting G before R. It checks pauses before link gaps when both are requested. If needed, a second pass tries earlier receipts, moving backwards. Without the checkbox it tries every receipt on the entered order, last first. Each window uses increasing duration and then increasing start. Failed controls are excluded and reported. A miss is inconclusive.

The first hit is the fifth receipt on order 31, GGGRG, with a 37 ms pause starting at 3,816 ms. Before reduction the grouped search covers 76,317 placements in 5,432 simulations including 31 controls. A separate native checker enumerates all 76,317 intervals without using the grouping. It agrees on the first hit. The error occurs at 3,861 ms. All 702 shorter nonempty subintervals fail to reproduce it. At the other start of 3,825 ms, only widths 37–45 fail. Longer interruptions can pass.

## Offline commands

Use Node 18 or newer. No packages are needed. Start in a checkout with fresh destination names. A rejected edit exits 1. An execution error exits 2. Inspect the JSON before treating either as a finding.

~~~sh
node output/orders/FirstCycle-link.mjs --baseline
node output/orders/FirstCycle-link.mjs tests/fixtures/isolated-fault.st
node output/orders/FirstCycle-link.mjs examples/independent/startup/FirstCycle/engineer.st

node tools/regression.mjs find tests/fixtures/isolated-fault.st out/isolated \
  --map examples/independent/startup/FirstCycle/map.json \
  --job examples/independent/startup/order.json --orders --sweep

node tools/regression.mjs check output/orders/FirstCycle-link.html \
  tests/fixtures/grade-delay.st --follow-up out/further
node out/further/regression.mjs --baseline
node out/further/regression.mjs examples/independent/startup/FirstCycle/engineer.st
~~~

The last check with `--follow-up` still reports rejection. On a qualifying wrong ID it writes a new directory with a reduced test for the edited program, the two recordings, map, adapter and any verified substitution. An unrelated failure such as changed motion cannot be recast as a hidden credit. The original regression remains necessary. The follow-up starts from the selected exposure. It repeats the reduction, while the separate timing-search log records the path to the initial exposure.

Independently compile trusted files with MATIEC and replay the search. The checker reads the regression as data. The optional wire check uses the isolated Modbus path for the incident and its repair.

~~~sh
make bootstrap tcp
python3 -m checks.sweep tests/fixtures/isolated-fault.st \
  examples/independent/startup/FirstCycle/map.json out/isolated/timing-search.json \
  --record out/isolated/record.json
python3 -m checks.dropin out/further/regression.html \
  --original tests/fixtures/grade-delay.st \
  --fix examples/independent/startup/FirstCycle/engineer.st --wire
~~~

## What is covered

For the targeted ticket, let d be its deposit time, u the first permitted fresh receipt scan and D the number of powered milliseconds required by the arm. The unmodified program supplies each order's timing. The arm releases after the first 70 percent of its transfer, rounded up. At most one powered tick occurs in a millisecond. Its earliest possible return is therefore h = d + floor(3D / 10).

For each trigger the grid covers every integer interval **[s, e)** with **d < s ≤ u** and **s < e ≤ h**. The first endpoint is included, the second excluded. The original incident remains a separate mandatory test even if it lies outside the grid. The program cannot pick its own exposure by changing its motion.

For GGGRG the release is at 3,807 ms, the first eligible scan at 3,825 ms and earliest return at 3,935 ms. Each of 18 start rows has between 110 and 127 durations. That gives 2,133 placements per trigger. The following counts are wrong credits on this one order.

| Trigger | Original | At least seven scans | Exactly five scans | Hand edit | Proposed edit |
|---|---:|---:|---:|---:|---:|
| Pause | 1,737 | 1,089 | 162 | 0 | 0 |
| Link loss | 948 | 480 | 0 | 0 | 0 |

The [third partial edit](../tests/fixtures/grade-delay.st) fails only if the last item is also a reject. It passes both maps on GGGRG. Changing only the last grade exposes it on GGGRR at 3,879 ms. Counts finish at three good and two reject. A full check therefore repeats both grids for **every grade sequence of the reduced length**. The clean original supplies new anchors for each. The other-order pass stops at the first rejection. The recorded order retains both complete maps.

Acceptance also requires the [original contract](../checks/contract.json), commands, physical events, motion, phase, and exact tape replay. The test compares every scan through the idle tail. Only the two counts and booked ID can differ. Corrected credits are checked against physical receipts. Missing work, a stopped line, altered movement and a later completion beyond the original allowance all fail. No requirement can be edited through the regression.

## Why the studio can skip duplicate work

- For link loss, the local permit remains active. Only acquisition is suppressed. Match the actual set of missed bus samples, including load-dependent jitter. An acquisition occurs before any return on the same millisecond. The sampling clock therefore follows the original history throughout the bounded window.
- For a pause, first match the inhibited scan times. From deposit until the earliest possible return, the arm is busy, the receipt is held, and no new part can load. Progress within the return stroke is invisible to the controller. Equal scan masks give equal input histories, hence equal state and queued commands up to that return bound for each deterministic program.
- Pauses between scans can still delay motion. For each version sum the effective servo-on ticks removed by the pause, accounting for output delay. Require equal losses within a group. At the bound the motion, input queues and pending commands coincide for each version. Subsequent behavior is deterministic. Different placements can have different intermediate motion and event times. At each placement the two **versions** must preserve movement. A command or phase difference already rejects the change.
- Process narrow widths first. Reuse a result only when the deadline cannot turn a later width into a pass. If the observed return was late, rerun the wider case. A [boundary test](../tests/test_window.py) returns at 2,560 ms on identical scans. Width 9 fails its 2,559 ms limit. Width 10 passes exactly at its limit.

The [native checker](../checks/window.py) exercises every physical interval on both compiled controllers. It can reuse an audit only for equal recorded words, events and deadline decisions after independently validating pause markers. The [additional-order reader](../checks/grade_return.c) replays all intervals and all input tapes directly, then [rechecks rejections in Python](../checks/grade_return.py). No grouped Studio outcome can grant native acceptance.

This is a bounded functional experiment on project-written controllers. It excludes other clocks in the new grid, multiple simultaneous interruptions, arbitrary plant dynamics, unsupported IEC features, field hardware and safety certification. The existing [clock transfer](import.md), [independent line](../results/imported) and [repeated interruptions](recovery.md) remain separate tests. Their counts overlap. Older HTML files retain their original checker. Load their data into this version of the studio and export again.
