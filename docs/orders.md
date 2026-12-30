# When the failing order is unknown

A five-piece job ends with four good pieces and one reject. The bin counters, final credited ID and final machine state all look right. For one scan the controller has credited the fourth ticket twice. A four-piece commissioning run never encounters the condition.

## Reproduce it from the studio

1. Open [CellProof.html](../output/CellProof.html) locally. Choose **Import ST → Unknown work order**. The example starts with the saved map and a four-piece order. The search uses the selected clocks and finds **GGGRG**. G means good and R means reject.
2. Check **Which grades matter at this timing?** The pattern `***R*` means only the fourth grade must be reject. Each asterisk permits either grade. Choose **Compare passing order GGGGG**. A new row appears below the original trace. The same scan shows ticket 4 on the faulty history and ticket 5 when the fourth item was good. Step forward once. The discrepancy disappears.
3. Set **Trigger** to **Delayed receipt**, then press **Find a failing order**. Compare the sampling gap, fresh input and first booking. Choose **Save order tests** for the search log and **Export regression** for a self-contained test. The log describes which orders led to the starting case. The regression repeats the ordinary search and reduction on the selected order.
4. Test [the deliberately incomplete edit](../tests/fixtures/narrow-fix.st). Both timing and standard order checks pass. The combined check rejects it on **GGGRR**. Then try [the hand edit](../examples/independent/startup/FirstCycle/engineer.st) or inspect the [one-line proposal](../evidence/orders/link/controller.patch). These are simulated candidates for review.

| Reduced exposure | Pause | Link loss |
|---|---:|---:|
| Physical release of ticket 5 | 3,807 ms | 3,807 ms |
| Start and width | 3,825 ms for 19 ms | 3,819 ms for 38 ms |
| First fresh image containing ticket 5 | 3,825 ms | 3,879 ms |
| First permitted credit | 3,852 ms | 3,879 ms |
| Reported ticket | 4 | 4 |
| Shorter intervals tested | 189 | 444 |
| Timing tests passed by the incomplete edit | 162 / 162 | 162 / 162 |
| Standard order tests passed | 504 / 504 | 504 / 504 |
| Combined tests passed | **56 / 64** | **88 / 96** |
| Combined tests passed by both reviewed alternatives | 64 / 64 | 96 / 96 |
| Portable export | [HTML](../output/orders/FirstCycle-pause.html) · [Node](../output/orders/FirstCycle-pause.mjs) | [HTML](../output/orders/FirstCycle-link.html) · [Node](../output/orders/FirstCycle-link.mjs) |
| Search and reduced record | [Search](../evidence/orders/pause/order-search.json) · [Replay](../evidence/orders/pause/record.json) | [Search](../evidence/orders/link/order-search.json) · [Replay](../evidence/orders/link/record.json) |

Both cases use a 9 ms scan, an 11 ms bus period and the alternate plant law. The 38 ms link gap delays the fresh receipt by 54 ms. The pause leaves the receipt visible but postpones permission. The credit error lasts one scan in each case. The [state exchange](../evidence/orders/pause/state.json) shows that exchanging the number of inhibited scans carries the mistake both ways. Exchanging the activity flag alone has no effect.

## Start with the unmodified block

Drop [FirstCycle.st](../examples/independent/startup/FirstCycle/FirstCycle.st) into a new studio session. The [terminal list](../examples/independent/startup/contacts.txt) and [reviewed map](../examples/independent/startup/FirstCycle/map.json) are separate from the code. The names have no automatic matches.

The program spends its first scan initializing a flag. **Infer from behavior** correctly finds no exact first-scan map. Choose **Probe after startup** with one empty scan. This keeps each raw Boolean pattern fixed with both integer inputs at zero, then measures a synthetic response. The production job and the regression still start from the declarations. The optional prefix is bounded to eight scans.

The first prediction was wrong. We [expected 288 maps](../examples/independent/startup/predictions.json). Two internal flags mirror the inverted grip and belt outputs. Their inclusion gives 1,152 possibilities and eight individual questions. The contact sheet confirms that all five commands use VAR_OUTPUT. That explicit instruction reduces the possibilities to 288 and the remaining questions to six. Choose the following six answers in the default order.

| Role | Terminal | Polarity |
|---|---|---|
| Good count | W730 | Normal |
| Run permitted | W935 | Inverted |
| Fresh bus image | W498 | Inverted |
| Drive ready | W458 | Inverted |
| Photoeye | W910 | Inverted |
| Inspection ready | W384 | Normal |

Review W924 as the credited field and the service inputs W678 = 1 and W353 = 0. Apply the map after the controls pass. **Save map** preserves your choices for later revisions. For other stations, only confirm the VAR_OUTPUT restriction if the actual conveyor, servo, grip, route and ticket commands are all declared outputs.

## How much was searched?

The screen tries every binary order of length two through six until its first qualifying failure, in increasing length and then lexicographic order with G first. It tests an undisturbed control before each set of pulses. A failed control prevents attribution for that order and is reported. The pause starts at the eligible final receipt. The link gap starts one millisecond after the physical release. There are up to four widths per trigger, defined in [the screen](../studio/orders.js) and re-derived in the [native checker](../checks/orders.py).

Both searches reach their first hit on order 31. The combined search tests 243 disturbances, the link-only search 123. The ordinary search can find a different occurrence on the selected order. It performs the [bounded reduction](import.md) and records its own starting schedule. A miss on the screen is inconclusive. Earlier receipts, other clocks and other pulse placements can behave differently.

For a reduced order of length five the comparison runs all 32 grade strings, each clean and disturbed. A match requires the original wrong ID and the same healthy and disturbed release, eligible receipt and return times. An unmatched clock, a failed control, a trap or another failure blocks a generalization. Every subset of witness positions is tested against all its completions. All tied smallest sufficient patterns are kept. Here all times match and all 16 orders with a fourth reject fail. All 16 with a fourth good piece pass. This is an exact statement about those simulated histories.

## Why a plausible edit passed

The [incomplete edit](../tests/fixtures/narrow-fix.st) keeps a fallback for consecutive rejects after a gap when a 19 ms timer has yet to expire. Three inhibited samples span 20 ms at the standard 10 ms scan and only 18 ms at the recorded 9 ms scan. The earlier checker tested the clocks and the grade combinations on separate panels. It accepted the edit for [the pause](../results/orders/first-pass/pause-node.json) and [the link gap](../results/orders/first-pass/link-node.json).

The current acceptance check crosses every grade string at each recorded length with its initial and reduced schedule and their clean controls. Duplicate jobs are removed. The pause has one distinct schedule plus a control at that length. Link loss has two schedules plus a control. Every run must meet the original requirements, preserve the original motion, commands and phase for that grade string, and match the candidate's replay of that run's exact original inputs. A failure in any panel rejects the candidate. Trial counts across panels overlap.

An older self-contained test keeps the checker it was exported with. Open the old HTML as a regression in the current studio and export it again to get the stronger check. The [current portable verdicts](../results/orders/link-node.json) include `grade_checks` and the first failed job. Files contain controller source. Keep private exports local.

## What if the edit only delays the failure?

Raising the threshold to seven inhibited scans passes even the combined checks above. The [return-window experiment](return-window.md) shows where the failure returns. New tests sweep both triggers on all same-length grade sequences. The exported verdict reports both full maps for the recorded order and the number of placements checked on other orders.

## Run without the studio

The portable Node files require no packages. The incomplete edit below is expected to exit with status 1.

~~~sh
node output/orders/FirstCycle-link.mjs --baseline
node output/orders/FirstCycle-link.mjs tests/fixtures/narrow-fix.st
node output/orders/FirstCycle-link.mjs examples/independent/startup/FirstCycle/engineer.st
~~~

To search unmodified code from a checkout, choose a fresh output directory. The order search replaces the supplied order and disturbances while keeping line parameters. A miss writes a log and exits with status 1. Setup errors exit with status 2.

~~~sh
station=examples/independent/startup/FirstCycle
node tools/regression.mjs infer "$station/FirstCycle.st" "$station/map.json" --empty-scans 1
node tools/regression.mjs find "$station/FirstCycle.st" out/new-order \
  --map "$station/map.json" --job examples/independent/startup/order.json --orders --kind link
~~~

The following native commands compile **trusted local source only**. The first check reproduces every order and disturbance up to the hit. The second validates the reduced regression and checks the hand edit with isolated Modbus TCP. The [build instructions](build.md) list prerequisites.

~~~sh
make bootstrap tcp
python3 -m checks.orders out/new-order/order-search.json \
  --original "$station/FirstCycle.st" --map "$station/map.json" --record out/new-order/record.json
python3 -m checks.dropin out/new-order/regression.html \
  --original "$station/FirstCycle.st" --fix "$station/engineer.st" --wire
make order-checks
~~~

The [frozen inputs](../examples/independent/startup/freeze.json) and [raw results](../results/orders) preserve the original prediction, the first failure of the mapping shortcut, the earlier false pass and the new checks. Drawbridge and FirstCycle share sorting logic. Their 352 additional comparisons each use the same seed, include overlapping order checks and are reported separately. The two hand edits passed those comparisons. The startup support and the joint check were developed after seeing these constructed cases. They are retrospective controls. No industrial field study, hardware run or safety claim is implied.
