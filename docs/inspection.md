# When the camera reports the wrong grade

[Paper](../output/pdf/camera-reports.pdf) · [LaTeX](../output/camera-reports-arxiv.zip) · [5 ms controller projects](../output/inspection-projects.zip) · [All 3,520 decisions](../results/inspection/audit.csv) · [Analysis plan](../experiments/inspection-protocol.md)

An inspection can finish on time and still give the wrong answer. The operator, robot and controller can agree on where a piece went while the work order says it went to the wrong tray. This experiment adds one simulated error to the completed camera verdict. The inspection log and desired grade stay intact for independent checking.

## See the same sample twice

Open the downloaded [studio](../output/CellProof.html) and choose **Camera lab**. Start with **Retained receipt**, **One reject · 5 ms** and **1 ms wrong verdict**. The four rows are compiled Structured Text programs. The lower panel groups PLC reads by the timestamp of their image.

1. Choose **Two scans**. Both the 280 and 285 ms scans read the same 280 ms sample. Both say good. The robot takes the reject at 286 ms. All 391 input and output records also fit a healthy good piece.
2. Choose **Timed check**. The piece stays at the camera until a different sample arrives at 300 ms. That report says reject. The controller starts its wait again and requests a grip at 350 ms. The robot takes the piece at 351 ms and returns at 710 ms. Compare [the healthy order](../results/inspection/demo/restart/healthy.json), [the misroute](../results/inspection/demo/restart/original.json) and [the new closed loop](../results/inspection/demo/restart/repaired.json).
3. Choose **Age limit · 7 ms**. An 8 ms error affects samples at 280 and 287 ms. A link outage suppresses the next reports. The **49 ms wait** uses the image from 287 ms at 329 ms, just as it reaches the inclusive age limit. The timed check requires eight periods on this line. It observes the correct grade at 350 ms and requests the right tray at 406 ms.
4. Choose **Persistent wrong verdict**. All four main controllers fail to identify the true grade. The studio disables the timed patch. A correct decision for both possible grades would require distinguishing information that this model never delivers. Stopping forever also fails the contract.

Each line has a real task period in the simulation. The timed patch is specific to the selected period and applies to the corresponding **original** source. The project download contains fully configured 5 ms tasks for the one-piece example. Run native checks only in a trusted checkout.

~~~sh
make inspection-demo
out/iec/inspection-restart/original
out/iec/inspection-restart/two-scans
out/iec/inspection-restart/repaired
python3 -m checks.camera_record examples/cellproof-camera.json --require timed
~~~

The programs print physical and controller counts. Use `--trace` on an executable for all rows and events. The two receipt designs start from their already repaired sources. The [5 ms projects](../controllers/inspection.md) exercise a new camera assumption, separate from the original [10 ms tasks](../controllers/README.md).

## Extract a reduced failure and a patch

To obtain a controller-specific diff, choose a three-piece job and a failing row. Save the comparison and use the filename shown by the browser. The following two examples use the default name. Move each saved comparison into the checkout or use its actual path.

| Work order in the menu | Camera condition | Controller to examine | Extraction option |
|---|---|---|---|
| 4 ms · 1050 mm/s · nominal | 8 ms error + lost frames | Two scans | `--witness two` |
| 25 ms · 800 mm/s · alternate | No extra fault | Fixed 13 periods | `--witness uniform` |

~~~sh
python3 -m checks.camera_record cellproof-camera.json --witness two --directory out/route-example
~~~

Save the second comparison separately before running its command.

~~~sh
python3 -m checks.camera_record cellproof-camera.json --witness uniform --directory out/time-example
~~~

Use a new output directory. Each contains `controller.st`, `proposed.st`, a unified diff, the reduced scenario, both full traces and a verification record. The program applies the patch only to a private copy, verifies the effect on the frozen inputs and checks the edited closed loop. For example, the retained-receipt deadline failure reduces to two pieces, no measurement error and no pause. The original returns at 2,560 ms against a 2,550 ms limit. It has the right counts. The edit returns at 2,010 ms.

A valid export can describe a failed test. Add `--require timed` for a nonzero exit on a timed failure. The [one-piece example](../results/inspection/demo/restart) has its own reduced case and patch. Witness extraction covers the three-piece panel. The unbounded inversion control is outside that panel.

## What can be guaranteed

The simulator records the sample time. The PLC gets the ordinary fourteen inputs including the freshness bit. It has no timestamp, sample counter, true grade or test label. Each scan reuses the same reported grade if its buffered image has not changed.

Assume a single wrong interval lasting at most 8 integer milliseconds, an accepted image age at most 42 ms, a constant task period, truthful ticket and validity information, and one true grade per unique ticket. Two bad samples can be at most 7 ms apart. Their reads can be another 42 ms apart because of image age. Two eligible, agreeing reports of the same ticket separated by at least **50 ms** must therefore have the correct grade. This argument concerns classification. It gives no deadline guarantee.

For a period of *P* milliseconds, round 50 divided by *P* up to a whole number of **elapsed** periods. The [ST editor](../cellproof/inspection.py) inserts this constant at the inspection decision. A disagreement or a changed ticket restarts the wait. Ineligible scans cannot authorize a pickup. All previous pickup, routing and counter logic remains in force. Compare the edits for the [retained receipt](../results/inspection/demo/restart/controller.patch) and [edge detector](../results/inspection/demo/edge/controller.patch).

The [constructed tests](../checks/camera_bound.py) align the first completed report with both clocks. For every supported period of 4–25 ms and both designs, every shorter wait in this guard family fails on at least one admitted job. All 220 shorter settings misrouted the piece. All 44 computed waits and 264 matching controls without inversion passed. The [test records](../results/camera-bounds.json.gz) and [audit](../evidence/camera-bounds.json) are separate from the matched panel. The argument does not cover recurring bursts, a changed period, an unreliable age signal or a faulty identity channel.

## What it cost

Each row below uses 176 matched settings. Every job has a 61 ms interruption. Every pass requires the right tray for each piece, exact receipt accounting, complete useful production by the original deadline and all other [contract obligations](../checks/contract.json). A wrong grade earns no extra time allowance.

| Cases passing all requirements | Original | Two scans | Fixed 13 periods | Timed check |
|---|---:|---:|---:|---:|
| Pause only | 176 | 176 | 168 | 176 |
| 1 ms error | 48 | 122 | 168 | 176 |
| 8 ms error | 48 | 120 | 168 | 176 |
| Link loss | 176 | 176 | 170 | 176 |
| 8 ms error and link loss | 1 | 2 | 168 | 176 |
| **Total** | **449** | **596** | **842** | **880** |

The fixed wait routed correctly and missed 38 deadlines. On the pause-only controls the timed edit added a median 144 ms per three-piece job. The original and timed versions processed 528 pieces each in 450,638 and 475,591 simulated milliseconds. That gives 70.30 and 66.61 pieces per simulated minute respectively. These targeted trials cannot estimate the incidence of wrong reports in a real cell.

A misroute also triggers A04, A05 and A07 because the contract compares the tally, final state and receipt history with the work order. A [separate ledger](../checks/receipts.py) reconstructs each physical tray from deposit events, then checks what the receiver could report and when the PLC must credit it. The [result](../evidence/camera-ledger.json) shows zero discrepancies on 365,438 scans of the 715 misrouted jobs. The extra flags are consequences of the wrong route. The original contract still rejects all 715. Tests against the original duplicate and lost receipt programs check that this ledger detects real accounting errors.

All 715 wrong-route and 38 late-return runs map to [359 distinct reduced comparisons](../results/camera-minima.json.gz). The [verifier](../checks/camera_minima.py) checked all 710 admissible single reductions, 63,305 recorded inputs and 909 changed output scans. One-step minimality allows one interval deletion, one millisecond trimmed at either end or deletion of the last workpiece. The clocks and motion law stay fixed.

## How to check the evidence

~~~sh
make inspection-demo
make inspection
make camera-bound
make camera-ledger
make camera-minima
make camera-parity
make inspection-paper
~~~

The [collector](../experiments/inspection.py) records every change to the nine outputs and hashes the complete per-scan histories. Each [compressed file](../results/inspection/raw) covers one scan period. A command vector remains in force until the next recorded change. The [independent checker](../checks/inspection.py) drives the ordinary plant with these commands and computes the altered observation from the sample time. It then feeds the reconstructed tape through a fresh compiled controller and requires exact agreement with all recorded decisions. This check reproduced 1,572,800 scans and 71,115 events. WebAssembly matched both complete histories for all 3,520 runs. The [reserved tests](../results/inspection/reserved.json) add 268 scenarios per design under the earlier sensor assumptions. All passed. They check regressions beyond the new camera panel.

The [summary](../results/inspection/summary.json) contains counts by condition and design. The paired panel shares parameters and cases. Its 3,520 executions are dependent. The simulator and compiler are shared between collector and checker. There is no physical camera, hardware-in-the-loop evidence or certification in these results.
