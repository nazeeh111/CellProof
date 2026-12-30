# CellProof

**Catch the wrong workpiece even when every counter looks right.** Drop a Structured Text sorting controller into the offline studio. Map its signals once. Follow an actual release through the network, PLC scan and executed source statements, then export the reduced case and check a correction on the same inputs.

[Download the self-contained studio](https://raw.githubusercontent.com/nazeeh111/CellProof/main/output/CellProof.html) · [IEC projects](output/controller-projects.zip) · [Five studies](#research-and-replication) · [Results](results/summary.csv) · [Editable models](models)

Save the HTML file and open it locally in a modern WebAssembly-capable browser. GitHub may display its source. The downloaded file includes all eight library examples, their controller sources, geometry, fonts, patches and audit records. It uses no server, account or device connection.

![The simulated conveyor, photoeye, camera, two-axis gantry and two receiving bins during the interrupted transfer](docs/cell.png)

## Try it without a toolchain

Choose **Import ST → Unknown work order**. The four-piece example order passes. The studio tries other orders and finds a failure on the fifth item. A 19 ms pause makes the controller credit ticket 4 for ticket 5. The counters finish correctly. So does the displayed ticket.

**Which grades matter at this timing?** compares all 32 five-piece orders. All 16 with a reject in position four fail. All 16 with a good item there pass. Click **Compare passing order GGGGG** and step one scan forward to see the discrepancy disappear.

[Walk through the case](docs/orders.md) · [Standalone pause test](output/orders/FirstCycle-pause.html) · [Delayed receipt test](output/orders/FirstCycle-link.html) · [One-line change](evidence/orders/link/controller.patch) · [Raw comparisons](results/orders)

The [deliberately incomplete edit](tests/fixtures/narrow-fix.st) passed 162 timing trials and 504 order checks. Changing the last grade at the recorded timing exposes the defect. The current checker rejects this edit on eight jobs for each trigger. The [hand edit](examples/independent/startup/FirstCycle/engineer.st) and the [proposed edit](evidence/orders/link/proposed.st) both pass. Older downloaded tests carry their own checker. Reopen them in this studio and export again for the expanded checks.

## Did the edit just move the fault?

In **Unknown work order**, select **Check my .st file** and try [the seven-scan edit](tests/fixtures/shifted-fix.st). It passes the original 19 ms pause. A **54 ms** pause also passes. At **55 ms** the next scan credits the wrong ticket. The timing map shows the first changed input, the affected scan and the final totals. **Reduce this failure** creates a second regression for the edited source.

For a controller with unfamiliar timing, use **Sweep return timings**. Select **Include all orders** if the work order is unknown. A [five-scan example](tests/fixtures/isolated-fault.st) escaped 992 quick tests. The sweep found it at 37 ms. The native checker independently replayed the first 76,317 placements and agreed on the first hit.

Every new regression tests both pauses and link loss on every grade sequence of the reduced length. On the five-piece example the hand edit and the proposed substitution each passed **136,512** simulated placements. Those results apply to one ticket and one interruption on this line.

[Run the timing experiment](docs/return-window.md) · [Raw results and earlier false pass](results/return-window) · [Attribution paper](output/pdf/receipt-attribution.pdf)

## Trace a single bad scan

Choose **Import ST → One-scan error after packet loss**. The robot releases ticket 2 at 1,214 ms. A 36 ms gap in bus sampling delays the first fresh receipt by 40 ms. At 1,270 ms the block credits ticket 1. The next scan fixes the display. Both final bin counts and even the last ID look right.

[Open the standalone regression](output/regressions/SortLane-link.html) · [Read the controller](examples/independent/SortLane.st) · [Review the one-line patch](evidence/imported/SortLane/controller.patch) · [Check your own code](docs/import.md)

The regression includes the original source. Keep private programs local. For an automated check, the exported Node test needs no installed packages.

~~~sh
node output/regressions/SortLane-link.mjs --baseline
node output/regressions/SortLane-link.mjs examples/independent/SortLaneFixed.st
~~~

**Check my .st file** preserves the binding, timing and original input trace. A candidate must complete production, preserve the original movement and pass both the timing tests and 504 checks covering all supported orders. A deliberately incorrect fifth-ticket edit passed the [earlier tests](results/imported/controls.json) and is rejected by the new sweep.

The three original [import examples](examples/independent) were written for this project. Their names, layouts and logic differ from the original library. One uses a private booking field, an on-delay timer, a rising edge and four inverted contacts. Their frozen edits passed 1,056 [additional native comparisons](results/imported), including 72 runs on a separately implemented conveyor. These are targeted simulations. The [import guide](docs/import.md) describes the supported language subset, signal contract and limits of the evidence.

## What if the tags are unfamiliar?

Choose **Import ST → Unknown terminals**. Start with no assignments and use the example terminal list. The studio finds 432 possible maps from 32,768 synthetic first scans. Twelve of the 23 roles agree across every map. Seven answers identify the rest. You can answer a different signal if you know the reject counter but have no label for the good counter.

The last choice matters. At 1,900 ms the timer example increments the correct tray for item 3. Its panel field reads **2**. Both other plausible fields read **3**, and monitoring either of them makes the same faulty run pass. Compare all three before applying the map. Review the [terminal walkthrough](docs/mapping.md), [independent native results](results/mapping) and [question bound](output/pdf/receipt-attribution.pdf).

For your own block, expand **Review signal assignments → Infer from behavior**. The shortcut looks for an immediate sorting response. For a controller that first initializes its state, **Probe after startup** can supply one to eight empty scans during signal discovery. Ordinary jobs still run from reset. Manual mapping remains available.

## Which stored value carried the error?

Choose **My controller → Same signals, different causes**. All four programs show the same one-scan mistake, even though the smallest set of internal values that can move the mistake differs. Try Logic C for three interacting values, then Logic D for two equally small explanations.

The [two-way test](docs/state.md) restores values observed in the healthy run, then tries giving the interrupted values to the healthy run. A match must clear every incorrect ID in one direction and reproduce the wrong ID in the other. It must preserve the other eight outputs throughout both recordings. No live controller is connected. A successful exchange helps explain a particular trace. The program edit has to pass a separate test.

## Restart before the next scan

In **Restart**, step from 638 to 660 ms. The first task instance published a good count of one. The next sees a stale image. Delaying storage by one scan silently loses the credit, even though both profiles finish with one good item. Explore the [12 histories with identical live inputs](docs/restarts.md), test each restart boundary and compare the three compiled recovery edits. The [periodic tasks](output/restart-projects.zip) run in a simulated memory fixture.

## Start at the duplicate count

At 1,000 ms the robot is carrying ticket 2. A 65 ms pause clears the controller's credit history. At 1,070 ms it sees the same receipt and counts ticket 1 again. Both programs release the same three pieces and finish at 2,062 ms. Only one records the right result.

| End of job | Physical good / reject | Reported good / reject |
|---|---:|---:|
| [Original](controllers/Cell.st) | 2 / 1 | **3 / 1** |
| [Proposed edit](evidence/incidents/restart/controller.patch) | 2 / 1 | **2 / 1** |

In **Replay**, step back one scan and compare the receipt with the booked ID. Open **Diagnosis & patch** to select a timing window or replay the two-piece, 1 ms witness. In **Scenario**, switch to alternate dynamics. The original pause then occurs before the second grip. **Verification** distinguishes the current local comparison from the independently checked archive.

## When the totals hide a reset

In **Interrupted cycle → Diagnosis & patch**, choose **Replay ID reset**. The booked ticket falls from 1 to 0 for one scan. Both final counts are correct. Choose **Remove I/O delay** and the same pause now causes an extra reject credit. Try **Pause on receipt** on the six-piece order to see how the two controller designs recover differently.

The [repeated interruption check](docs/recovery.md) covers all 126 supported good/reject orders under both plant laws. The original controllers failed 748 of 1,512 comparisons, including 248 with correct final totals. Both edits passed every assigned job and preserved the motion commands and physical events. Run `make recovery-demo` for the [one-scan failure and patch](evidence/credit-reset).

## Test the same failure on a changed line

Open **Timing lab** on the duplicate count example. The original pause at 1,000 ms now misses the transfer. The sensor rule waits until ticket 2 is in transfer, preserves the original 30 ms delay and pauses at **1,130 ms**. Select that time to see the extra credit at 1,200 ms. Explore 117 operating points or choose one of the 840 archived cases across the seven benchmark programs. Save the comparison for [independent replay](docs/replay.md).

On 840 previously selected cases, the sensor rule retained **704** failures with a passing edit after retuning, versus **586** at the original time. It gained 131 and lost 13. The [companion paper](output/pdf/sensor-replay.pdf) and [LaTeX source](output/sensor-replay-arxiv.zip) include the paired analysis and a proof for reducing sampled pulse tests. The [unpruned check](results/pulses/verified.json) matched every scan and event in 100,540 executions.

For a harder diagnosis, choose **False photoeye → Diagnosis & patch → Open the 1 ms failure**. All three pieces finish, but one reject reaches the good tray. [Trace the grip to its issuing scan](docs/diagnoses.md#when-a-photoeye-fault-looks-like-braking) and compare the proposed edit with a brake timer correction.

## Can two scans share one wrong camera report?

Choose **Camera lab → Two scans**. A reject appears good on two successive scans. Both used the same image. Its entire 391-scan history matches a healthy good piece. Choose **Timed check** to see the new observation at 300 ms that changes the decision. Choose **Persistent wrong verdict** to see where the controller cannot infer the true grade.

In a separate panel the two-scan rule misrouted 284 of 880 jobs. A fixed 13-period wait restored routing and missed 38 production deadlines. A period-specific wait passed all 880, with a median cost of 144 ms on the pause-only controls. The [inspection guide](docs/inspection.md) explains the bounded error assumption, six [5 ms IEC projects](output/inspection-projects.zip), and how to export a reduced replay and controller patch for each of the 753 failed runs.

## Reproduce from source

Use Python 3.10+, Git, Make, C and C++17 compilers, Bison and Flex. The complete tests also use Node 22 or later. The first build fetches pinned [MATIEC](https://github.com/beremiz/matiec/tree/dd35fae5004b5c678a8e31d0afe96fd504f7166b) and [lwIP](https://github.com/lwip-tcpip/lwip/tree/77dcd25a72509eb83f72b033d219b1d40cd8eb95) sources. The core replay uses only the Python standard library. Tests were developed on macOS arm64.

~~~sh
git clone https://github.com/nazeeh111/CellProof.git
cd CellProof
make replay
make test
make verify
make ticket-demo
make restart-demo
make inspection-demo
python3 -m checks.lab examples/cellproof-restart-timing.json --wire --require milestone
~~~

A successful replay prints an expected failure followed by a pass. Each version runs directly and through a private Modbus TCP stack. The packet audit checks 992 transactions per version. The separate checker recompiles the ST, matches all 496 archived input records, reruns each closed loop and applies the original requirements to paired unseen scenarios. Work files stay in the ignored build and output directories.

~~~sh
make find
python3 -m checks.verify --incidents out/incidents --wire
python3 -m cellproof replay --project vision
python3 -m checks.candidate evidence/incidents/restart/proposed.st --rounds 16
~~~

The candidate checker freezes the supplied edit and draws a new scenario seed. It records that seed and per-case results. Reproduce the [270-case review](evidence/fresh-review.json) with the additional flag `--seed 1584041126`.

## Run a complete IEC task

Each of the eight [controller projects](controllers/README.md) includes the original and repaired Structured Text, a periodic task, the resource and configuration, a scenario and a diff. The separate native executables use the MATIEC-generated scheduler. Their process images are backed by the simulated cell. To build the [source bundle](output/controller-projects.zip) locally and check all 16 traces, run the following.

~~~sh
make projects
out/iec/restart/original
out/iec/restart/repaired
~~~

The [task checks](evidence/scheduled.json) require exactly one program invocation per 10 ms tick. They compare every scan and physical event against the archive. A deliberately mismatched 11 ms configuration must fail before the first scan. These runs test simulated scheduling only.

## Diagnose several issues in a SortCell block

Use a trusted function block implementing the [SortCell interface](docs/model.md). The tools compile native code, so do not run untrusted programs. The following example combines four faults. Search never receives the corrected controller. Each accepted development step must fix its witness and keep earlier successful runs working.

~~~sh
python3 -m cellproof.commission examples/compound.st --out out/my-review
python3 -m checks.job examples/compound.st out/my-review --seed 759984838
~~~

Use a fresh output directory. The [four-step record](evidence/compound) contains original and edited traces, reduced triggers, interventions and unified diffs. The [separate verdict](evidence/compound-verdict.json) covers 138 jobs. The editor can abstain if the observed fault lies outside its small grammar. It never writes back to the source project or a controller.

## A missed receipt

The **Missed receipt** example uses a second controller design. It shows how a pause can also erase a credit. The usual 58 development cases miss this defect. Probing one scan before, on and after input changes finds it. The [reduced replay](evidence/edge/step-01/minimal.json) needs just one piece and a 1 ms pause.

~~~sh
python3 -m cellproof replay --project edge --wire
python3 -m cellproof.commission examples/edge.st --transitions --out out/edge-search
python3 -m checks.job examples/edge.st out/edge-search --seed 1797442087
~~~

Open **Verification** to compare the counts. Download both ST files and the patch under **Diagnosis & patch**. To replay an exported studio case, use the following command with the downloaded filename. It selects the recorded controller and compares both complete traces against native execution.

~~~sh
python3 -m cellproof replay --case cellproof-edge.json
~~~

## Evidence by failure

| Seeded decision | Consequence | Replay and edit |
|---|---|---|
| Receipt reset | Duplicate count on resume | [Restart](evidence/incidents/restart) |
| Early photoeye | Empty grip | [Beam](evidence/incidents/beam) |
| Brake timer | Pick during coast | [Brake](evidence/incidents/brake) |
| Jam latch | Belt stays stopped after release | [Jam](evidence/incidents/jam) |
| Servo hold | Interrupted transfer cannot finish | [Servo](evidence/incidents/servo) |
| Inspection timeout | Piece moves before a verdict | [Vision](evidence/incidents/vision) |
| Stale-frame exception | Powered request after expiry | [Network](evidence/incidents/network) |

[Compare competing explanations](docs/diagnoses.md) and the observations that distinguish them.

## What the discovery experiment found

[Read the discovery paper](output/pdf/timing-repair.pdf) · [Download LaTeX](output/timing-repair-arxiv.zip)

In 672 matched jobs per view, joint timing reached a verified repair in **526** jobs and the collapsed model in **485**. With a miss charged as test 15, the mean score improved by 0.84. Among the 466 jobs both solved the difference was 0.27. A [clean repetition](results/repeat) reproduced all 3,360 campaign decisions and 47,040 disturbance choices. Median charged compute time among successes changed from 2.34 s versus 2.26 s in the first run to 5.01 s versus 5.02 s in the repeat. Joint timing reduced missed repairs in this experiment. The timing data show no consistent speed advantage.

The seven benchmark programs share one design and converge on one corrected source. All 168 adaptive-policy successes under joint timing came during calibration or the first seven proposals, before feedback-based reallocation. The results cannot be attributed to learning. See the [protocol](experiments/protocol.md), [raw trials](results/raw), [timing windows](results/windows), [negative controls](evidence/controls.json) and [reproduction guide](docs/experiments.md).

Two [follow-up tests](docs/experiments.md#post-hoc-transfer-check) show why the exact instant matters. Switching the plant law while preserving the selected disturbances retained 412 joint and 388 collapsed diagnoses. In the second controller, all 144 pauses coinciding with the first receipt scan lost a count. All 288 neighboring placements passed. The [edit](evidence/edge/combined.patch) passed all 432 placements with the same physical actions. These tests are separate from the matched comparison.

For any accepted row, [extract its replay and patch](docs/experiments.md#reading-one-failure). The [reduction audit](results/minima.json) covers 1,184 distinct reduced failures across 2,469 accepted jobs.

## Research and replication

| Question | Manuscript | LaTeX | Protocol, data and reproduction |
|---|---|---|---|
| Which testing policies find a verified repair under matched budgets? | [Discovery](output/pdf/timing-repair.pdf) | [Source](output/timing-repair-arxiv.zip) | [Campaigns](docs/experiments.md) |
| Which failures recur after motion and clocks change? | [Sensor replay](output/pdf/sensor-replay.pdf) | [Source](output/sensor-replay-arxiv.zip) | [Matched replays and pulse grids](docs/replay.md) |
| When do repeated camera readings support a correct decision? | [Inspection](output/pdf/camera-reports.pdf) | [Source](output/camera-reports-arxiv.zip) | [Observation and throughput tests](docs/inspection.md) |
| What state must survive a task restart? | [Restart state](output/pdf/restart-state.pdf) | [Source](output/restart-state-arxiv.zip) | [Recovery bounds and comparisons](docs/restarts.md) |
| Which field shows the wrong credit and which private values can move it between runs? | [Attribution](output/pdf/receipt-attribution.pdf) | [Source](output/receipt-attribution-arxiv.zip) | [State comparisons](docs/state.md) |

The five studies ask different questions. Their counts and budgets should be interpreted separately. Each source package builds independently. Reference records for [discovery](paper/README.md), [replay](paper/replay/README.md), [inspection](paper/inspection/README.md), [restart state](paper/restart/README.md) and [attribution](paper/attribution/README.md) accompany the articles.

## Engineering handoff

- [Model and protocol](docs/model.md) covers the scan ABI, workpiece ledger and isolated TCP capture.
- [Mechanical and electrical handoff](models/README.md) includes OpenSCAD, STEP, the bill of parts, ngspice models, signal mapping and analytical checks.
- [Between-scan motion](docs/motion.md) compares the kinematic trajectory with URDF velocity limits and flags fast returns in the studio.
- [Recorded robotics](models/robotics/README.md) includes a ROS 2 MCAP recording, URDF, SRDF, SDF and a MoveIt 2 / Gazebo replay package. Run `make recording` to reconstruct the extra credit from [recorded observations](evidence/ros2/reconciliation.json) without running the simulator. Two isolated Jazzy runs checked 496 live joint messages, 496 MoveIt configurations and 1,488 Gazebo poses each. Run `make robot-readback` to check the [observations](evidence/ros2/live) against the recording. Playback uses kinematic display models.
- [Build and evidence guide](docs/build.md) separates the optional dependencies, direct verification commands and remaining limits.

**Simulation only.** The controller runs in software. No hardware-in-the-loop experiment, machinery connection, functional-safety assessment or safety certification is represented. The system cannot authorize operation, change safeguards or deploy a repair. There is no AI in the execution path.

Original software, models and accompanying materials are [MIT licensed](LICENSE). The separately built toolchains and IBM Plex have their own [notices](NOTICE.md).
