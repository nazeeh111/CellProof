# When the job ends with the right counts

A two-piece order ends with one good piece and one reject. Even the two count registers agree on **every scan** of the original and repaired controllers. The only different output is the booked ticket ID on one scan. It drops to zero when the run permit goes low. This violates the existing receipt rule A04. With a different I/O delay the same defect produces a lasting extra credit.

Choose **Interrupted cycle → Diagnosis & patch → Replay ID reset** in the [offline studio](../output/CellProof.html). At 1,230 ms switch between **Original** and **Repair**. The display below the twin shows the receipt and the booked ID. Step forward one scan, then try **Remove I/O delay** from the same panel.

## Three scans that distinguish the causes

The original program [clears its memory](../controllers/Cell.st) while the robot is busy and the permit is low. The stored receipt comes from the physical release. The booked ID is the last receipt credited by the controller. At 1,214 ms the robot releases ticket 2. The PLC first sees its receipt during a 1 ms pause.

| PLC time | Permit | Last receipt | Original booked ID | Edited booked ID | PLC good / reject, both |
|---:|---|---:|---:|---:|---:|
| 1,220 ms | On | 1 | 1 | 1 | 1 / 0 |
| 1,230 ms | Off | 2 | **0** | **1** | 1 / 0 |
| 1,240 ms | On | 2 | 2 | 2 | 1 / 1 |

The old and edited programs receive the same 346 input records, release the same pieces and finish at 1,333 ms. The [edit](../evidence/credit-reset/restart/controller.patch) keeps the previous booking until the new one is permitted. The [independent replay](../evidence/credit-reset/verification/restart.json) finds just one changed output scan. It checks both programs over an isolated Modbus TCP link with 692 transactions each and qualifies the edit on 268 reserved jobs.

The [interventions](../evidence/credit-reset/restart/diagnosis.json) help separate timing from grade or lost data.

- Removing the pause clears the failure. Exchanging the grades preserves the reset.
- With both I/O delays set to zero, pickup also happens earlier. Ticket 2 now lands at 1,191 ms and is already booked before the pause. On resumption at 1,240 ms the controller credits it again. A later receipt would be needed to explain another real delivery. There is none.
- Deleting the only interval or dropping the last piece clears the two-piece example. The interval is already 1 ms. This gives a one-step minimum with the clocks fixed.

## Interrupt every piece

Choose **Pause while carrying** or **Pause on receipt** under **Diagnosis & patch** for either **Interrupted cycle** or **Missed receipt**. Each setting runs a six-piece order with a temporary obstruction, a burst of delayed packets and one pause per piece. The studio derives the pause times from the compiled original, accounting for the effect of each earlier pause. It reuses the finished schedule on the edit. This is an offline test procedure.

On the nominal alternating order GRGRGR, six pauses produce the following results. In all four comparisons the plant releases three good and three rejected pieces. Every job finishes at **4,223 ms**. Within each row, both programs receive the same schedule. The two controller designs can observe receipts at different times.

| Original design | Placement | Original good / reject | Edited good / reject | First A04 error |
|---|---|---:|---:|---:|
| Retained receipt | Carrying | 6 / 5 | 3 / 3 | 1,160 ms |
| Retained receipt | Receipt | 3 / 3 | 3 / 3 | 1,410 ms |
| Receipt change detector | Carrying | 3 / 3 | 3 / 3 | None |
| Receipt change detector | Receipt | 0 / 0 | 3 / 3 | 750 ms |

A carry pause can erase the booking of the preceding ticket. A receipt pause can instead consume an input change while accounting is inhibited. The [second edit](../evidence/edge/step-01/change.patch) preserves that change for the next permitted fresh scan.

## What the check covers

The [native test](../checks/recovery.py) enumerates all 126 binary grade orders of lengths one through six, both plant laws and both receipt designs. It keeps the default 10 ms PLC and 7 ms sampler. The wedge acts from 100 up to 185 ms, the packet disturbance from 350 up to 455 ms. The control contains these two faults alone. The other two schedules add a 1 ms pause per ticket on the first fresh image showing a busy transfer before deposit, or on the first fresh image carrying its receipt.

For each controller, law and placement, six pilot replays set the successive pause times for GRGRGR. The first few times are used for shorter orders. The checker rejects any row that misses its intended trigger on either program. The 48 pilot executions are outside the 1,512 original and edited pairs. Every pair must preserve all physical events, inputs, commands and phases. The [pinned requirements](../checks/contract.json) and a [separate ledger](../checks/receipts.py) using actual releases must agree on the first credit error. A stopped or misrouting program cannot pass.

| Schedule | Pairs | Original failures | Failures with correct final totals | Edited passes |
|---|---:|---:|---:|---:|
| No added pause | 504 | 0 | 0 | 504 |
| Carrying | 504 | 248 | 0 | 504 |
| Receipt | 504 | 500 | 248 | 504 |
| **Total** | **1,512** | **748** | **248** | **1,512** |

Each side covers 7,704 tickets, 5,136 pauses and 1,225,152 scans. The [record for every job](../results/recovery/jobs.csv) includes pause times, first credit errors, three register values per controller, deadlines and full scan and event digests. The [summary](../results/recovery/summary.json) includes the twelve templates and program digests. The [WebAssembly check](../tests/recovery.mjs) reconstructs the schedules independently and compares every history.

This is a post hoc stress test. The [original discovery screen](../cellproof/screen.py) flagged 500 of the 748 failures. The [additional probe](../cellproof/credit.py) checks for a decreasing booked ID when the screen is silent. It caught the other 248 after that pattern was identified on this panel. This is an in-sample result. Neither the original scores nor the acceptance rules were changed. The order grid exhausts the supported grade strings only. Other clock settings, interruptions, resets that lose memory and physical equipment remain outside this check.

## Reproduce

~~~sh
make recovery-demo
python3 -m cellproof replay --case examples/receipt-reset.json --wire
make recovery
make recovery-parity
~~~

The demo rebuilds the [incident package](../evidence/credit-reset) and checks the patch, raw scans, two independent packet captures and reserved verdicts against the archive. To try another trusted scenario, use a fresh destination for its evidence.

~~~sh
python3 -m cellproof find --project restart --case examples/receipt-reset.json --out out/my-reset
python3 -m checks.verify --project restart --incidents out/my-reset --wire --out out/my-check
~~~
