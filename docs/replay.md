# Replay a fault after a line change

[Read the article](../output/pdf/sensor-replay.pdf) · [Download LaTeX](../output/sensor-replay-arxiv.zip) · [Study design](../experiments/replay-protocol.md) · [Every decision](../results/retime/audit.csv) · [Pulse maps](../results/pulses)

A line change can make an old regression test appear to pass. First check whether the unmodified program can still fail for the same reason. Then ask whether the proposed edit passes that exact test.

## Follow the second piece

Open the downloaded [studio](../output/CellProof.html). Leave the duplicate count example selected. Choose **Timing lab**. The same 65 ms pause now runs three ways on a line with different motion, processing and communication delays.

| Rule | Original cue | Delay | New cue | Pause starts | Result for the unmodified program |
|---|---:|---:|---:|---:|---|
| Fixed time | Job start | 1,000 | Job start | 1,000 | No violation |
| Ticket arrival | 670 | 330 | 760 | 1,090 | Counts ticket 1 twice |
| Sensor milestone | 970 | 30 | 1,100 | 1,130 | Counts ticket 1 twice |

All times are in milliseconds. The last rule waits for the first fresh input reporting that ticket 2 is in transfer, then waits 30 ms more. Choose **1,130 ms**. The first permitted scan after the pause is at 1,200 ms. Check the receipt and the booked ID there. The proposed edit preserves the credit history and the physical operation.

Return to **Timing lab**. Change a scan period or startup pause, then select **Run comparison**. Each of the 117 squares tests a belt speed and robot service time. A square compares fixed time with the milestone rule. Select one to see all three rules, including the ticket control. An exclamation mark means the unmodified program already fails without the selected fault. The **Source case** menu groups the archived retuned jobs by their recorded outcome for the current controller. The live result can change when you change the line. The separate missed-receipt controller is outside the 840-case study.

Hatching marks a service time that exceeds the slide speed in the [kinematic model](motion.md). Select a hatched cell to see the peak and rerun the two controller versions at the shortest nominal setting consistent with the modeled axis limits. The service time is the only field changed by that button. The application leaves the original replay and published timing estimates intact.

Select **Save comparison**. The JSON stores the two line configurations, rule definitions and observations. A clean checkout can check the [included example](../examples/cellproof-restart-timing.json) as follows.

~~~sh
make bootstrap tcp
python3 -m checks.lab examples/cellproof-restart-timing.json --wire --require milestone
~~~

Substitute a saved file for the example. The verifier runs the bundled controller sources. It reconstructs the trigger from ordinary fixed schedules, replays the original input tape through the edit, audits the two closed loops and compares the recorded results. With `--wire` it also repeats each realized pair over isolated Modbus TCP. An altered observation fails verification. A correctly recorded miss can be valid evidence. Use `--require clock`, `--require ticket` or `--require milestone` to require a successful reproduction by a particular rule. On this example `--require clock` exits with status 1 because the fixed pause misses the alert. Inspect the [complete report](../evidence/timing-lab.json) for per-rule checks, trace hashes and packet counts.

## How the experiment treats a miss

The [plan](https://github.com/nazeeh111/CellProof/blob/1f60fdcc51b92bc00228f4acef0b4f4739601315/experiments/replay-protocol.md) was recorded locally before running the new comparison. The earlier alternate-law clock results were known. The design measures replay conditional on a previously accepted case. The [discovery benchmark](experiments.md) asks a different question and its policies and results are unchanged.

1. Take the 526 joint and 485 collapsed submissions. Separate eight calibration failures with no selected disturbance. Deduplicate the remaining 1,003 by profile, controller, kind, onset and duration. Keep [all links to the original proposals](../results/retime/source).
2. Use only fresh, permitted input scans strictly before the disturbance. For each ticket and sensor condition, record its first observation. Choose the latest of those first observations and retain the positive delay to injection. The ticket control sees only current ticket IDs. Both rules fall back to fixed time on the same 33 sources with no earlier cue.
3. In the new [native run](../native/trigger.h), observe delivered inputs online. Apply the disturbance once, preserving width. A missing or late signal is a miss. The rule receives no future input, plant position, controller memory, qualification results or retry.
4. Run the same rule on the frozen edit. A [separate checker](../checks/retime.py) reconstructs the first signal without the selected disturbance and runs immutable schedules. It compares the [online records](../results/retime/live) with fresh executions. Only a passing baseline, recurrence of the same alert category, an independent original violation and a passing edit at the same realized instant earn credit. Receipt fixes must preserve all delivered inputs and physical events.
5. Enforce [the original requirements](../checks/contract.json) through the idle tail. They include command prerequisites, ordered completion, routing, exact accounting, inhibition while paused or stale, and a productive deadline. A permanent stop fails. The separate checker shares the simulator and compiler, so a common modeling error remains possible.

| Line configuration | Fixed | Ticket | Milestone | Gained | Lost | Baseline already failed |
|---|---:|---:|---:|---:|---:|---:|
| Retuned motion and clocks | 586 | 626 | 704 | 131 | 13 | 31 |
| Alternate law only | 641 | 676 | 765 | 128 | 4 | 28 |
| Startup pause | 289 | 809 | 808 | 519 | 0 | 17 |

Each row uses the same 840 source cases. Gains and losses compare milestone with fixed time. The main estimate is (131 − 13) / 840, or **14.05 percentage points**. The 95% percentile interval runs from 9.73 to 18.16 points when resampling the 24 complete source profiles 10,000 times. Eighteen profiles improved, four tied and two declined. Equal weighting of profile averages gives 13.54 points. A separate [SQL check](../checks/estimate.py) recovers the verdicts from the observations and recomputes the paired tables. As a sensitivity check, [omitting each profile in turn](../evidence/retime-estimates.json) gives 13.10 to 14.73 points. This range is distinct from the bootstrap interval. The controls reuse the same cases. Startup overlaps 371 fixed pulses and only 33 pulses under each relative rule, so the very large startup effect has a simpler explanation.

In the primary comparison 573 cases succeeded under both rules and 123 under neither. Those 123 include 31 originals that failed even without the selected disturbance. Ignoring baseline status would credit 615 fixed and 733 milestone cases. Twelve of the 13 lost cases no longer violate a requirement. In one brake case the pickup request still violates rule A06, but the roller has stopped by the time the robot acts. The physical alert has changed. The stricter score records a miss.

The [summary](../results/retime/summary.json) includes per-controller counts and results by originating policy. An origin can share a test with another origin. The [execution ledger](../results/retime/checks.json) records 16,534 executions for 17,640 online requests and 11,824 executions for 45,360 checker requests. Reusing identical executions does not increase the sample size. The seven seeded programs share a controller design and a corrected source. No estimate here applies to arbitrary controller designs or measured lines.

## Find the missed photoeye input

Select **False photoeye**, then **Timing lab**. From **Fixed only** choose profile 1215 with a 15 ms glint at 120 ms. The clock rule samples the glint at 132 ms, the PLC reads it at 135 ms and an empty grip occurs at 139 ms. The milestone rule starts at 114 ms. Its pulse is sampled at 118 ms. The scan at 120 ms is still using the 105 ms sample and the 135 ms scan sees the 132 ms sample. The glint disappears between scans.

In **Diagnosis & patch**, find **What the photoeye misses**. Try both placements on the pulse map. Then select **Open the 1 ms failure**. The optical sample at 268 ms leads to a moving pickup at 289 ms. Follow the [command back to its source](diagnoses.md#when-a-photoeye-fault-looks-like-braking) before deciding which branch to edit.

~~~sh
make optical
python3 -m cellproof replay --project beam --incidents evidence/optical --wire
python3 -m cellproof replay --project beam --case evidence/optical/beam/minimal.json
~~~

The [controller-only diff](../evidence/optical/beam/controller.patch) removes a speculative pickup. The [separate inspection](../evidence/optical/verification/beam.json) replays 331 original inputs and 268 reserved jobs. Each program also has a 662-transaction capture. The new localization rule was written after observing this example. Its six affected groups are regression cases.

## Enumerate only distinguishable pulses

A single false photoeye or input-link outage affects this simulator exclusively at bus sample attempts. Start from an unclassified interval and run both versions. Combine all attempted sample times from the pair, including suppressed reads. A second interval of the same kind is equivalent if it contains exactly the same subset of those times. Until the next read, both executions of each program see the same state. At that read they see the same disturbance. Induction keeps subsequent read times equal even when the clock depends on the current ticket. The [proof and endpoint inequalities](../paper/replay/main.tex) cover the empty subset as well.

The [enumerator](../experiments/pulses.py) reconstructs the pulse bit for every scan and accounts for the duration-dependent deadline separately. This optimization excludes direct permit changes, mechanical disturbances, multiple pulses and modified plant code. Two 1 ms pauses at 999 and 1,000 ms both miss bus reads yet only the second breaks the count. The [exhaustive audit](../checks/pulses.py) includes this counterexample.

| Grid | Starts in ms | Widths in ms | Settings | Representative pairs | Original violations | Edited violations |
|---|---|---|---:|---:|---:|---:|
| [Photoeye](../results/pulses/photoeye.csv.gz) | 0–2,000 | 1–20 | 40,020 | 343 | 10,209 | 0 |
| [Input link](../results/pulses/communication.csv.gz) | 0–249 | 60–100 | 10,250 | 83 | 8,897 | 0 |

The two grids were chosen after observing losses. All integer settings in these ranges are present. The reduced pass needed 852 program executions. The full comparison deliberately ran all 100,540 and [matched](../results/pulses/verified.json) 46,808,740 scan records and 1,820,448 events. The checker also reruns the 852 representatives to construct its own expected traces and executes two direct-permit controls. That brings the checker to 101,394 calls and the combined experiment to 102,246. The [execution ledger](../evidence/pulse-cost.json) counts each completed call to the compiled plant. Elapsed time, other grids, physical transients and other simulators require separate evaluation.

## Reproduce the evidence

~~~sh
make lab                 # Example export and isolated TCP
make retime-report       # Archived observations to paired estimates
make retime              # New online runs, fixed replay and archive comparison
make lab-parity          # All 7,560 interactive decisions versus native records
make pulses              # Reduced enumeration and record comparison
make pulse-audit         # Includes the full grid replay
make optical             # Diagnose, reduce, apply the requirements and compare
make replay-paper        # Regenerate figures, bundle, extract, compile and render
~~~

See the [build guide](build.md) for dependencies. Fresh runs write to `out/` and `build/`. The paper target also writes the generated tables and distribution files. Set `REPLAY_DIR` and `PULSE_DIR` to new directories to keep separate runs.
