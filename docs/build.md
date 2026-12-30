# Build and evidence guide

From the repository root, `make replay` bootstraps the two native dependencies using immutable Git revisions. A clean build requires network access to the upstream Git repositories once. The replay itself uses only the private simulated loop interface. The test suite uses the Python standard library and Node 22+ for compiler comparisons. The optional paths below have additional requirements.

| Command | Extra requirement | Observation |
|---|---|---|
| make projects | None | Compile all 16 complete configurations, run standalone programs and reject an 11 ms task on a 10 ms clock |
| make check | Node 22+ | Tests, independent checks, patch application, packet analysis and native/WebAssembly agreement |
| make find | None | Recompute the seven incident sets under out/incidents |
| make report | None | Tables from archived raw files |
| make repeat | Python standard library only | Compare both complete archives and reproduce every row of the second report |
| make study | Z3 4.15.5 | Full matched discovery, blind qualification, and replication comparison |
| make minima | None | Recompile each distinct reduced failure, check its patch and test every one-step reduction |
| make transfer | None | Recheck the originally selected witnesses under the alternate plant law |
| make edges | None | Recheck 432 receipt pauses and compare the full result with the archive |
| make lab | Node 22+ | Compare all three replay rules on the example, including the original input tape and isolated Modbus TCP |
| make lab-parity | Node 22+ | Compare all 7,560 interactive rule outcomes with the independent native record |
| make retime-report | None | Recompute the paired estimates from the archived observations |
| make retime | None | Reproduce the online experiment and compare the independent fixed-schedule audit with the archive |
| make pulses | None | Enumerate two integer pulse grids using representative pairs and check the expanded records |
| make pulse-audit | None | Also run both programs directly for all 50,270 pulse settings |
| make optical | None | Rediscover and verify the 1 ms photoeye case, six affected pulse groups and a brake control |
| make inspection-demo | None | Search for a single-sample misroute and verify all six configured 5 ms tasks and the camera export |
| make inspection | None | Regenerate the 3,520 camera trials, replay both directions, check 536 reserved jobs and compare the full archive |
| make camera-parity | Node 22+ | Compare all camera scan and event hashes in WebAssembly with independent native checks |
| make camera-ledger | None | Distinguish actual tray credits from work-order violations on every inspection job |
| make camera-bound | None | Test every shorter wait in the specified family at every supported task period |
| make camera-minima | None | Rebuild and check the 359 distinct reduced inspection comparisons |
| make studio | WASI SDK 35 clang and Node 22+ | Rebuild generated programs and the single-file operator studio |
| make offline | Node, linkedom 0.18.15 and @napi-rs/canvas | DOM and actual canvas checks, including all embedded content hashes |
| node checks/ui.cjs | Playwright with its browser, or CHROME pointing to a local executable | Optional full browser layout and interaction checks |
| make motion | None | Compare sampled slide speeds with the continuous profile across 5,148 simulated jobs |
| make motion-parity | Node 22+ | Reconcile these jobs, the web renderer and native traces |
| make models | C++17 | Rebuild the mechanical and robot models and parse the sampled trajectory |
| node checks/cad.cjs | OCCT_JS pointing to occt-import-js | Reopen the STEP export and compare each solid, volume and boundary |
| make electrical | ngspice 47 or NGSPICE set to the executable | Compare a transient solution to closed-form values |
| make recording | Python standard library only | Reconcile counts, transforms and receiving trays from the ROS 2 recording and robot models |
| make bag | mcap 1.7.0 and mcap-ros2-support 0.7.0 | Encode and read back the ROS 2 observation file |
| make paper | pdfLaTeX, amsmath, amssymb, geometry, booktabs, xcolor, hyperref, pdftoppm | Recheck all five papers, package two TeX files per article, extract, compile three times without shell escape and render all pages |
| make inspection-paper | Same as make paper | Build only the article on repeated camera readings |
| make replay-paper | Same as make paper | Build only the article on sensor-triggered replay |

| make attribution-paper | Same as make paper | Recompute state explanations, intervention outcomes and timing tables before packaging |
| make state-challenge | Node 22+ | Compare all 64 generated controller variants in two compilers against a Boolean oracle |
| make restart-paper | Same as make paper | Build the state recovery article and compare its data with the raw records |
| make order-demo | Node 18+ | Check startup probing, unknown orders, controls and acceptance at the recorded clocks |
| make order-exports | Node 18+ | Recreate both fifth-item exports and the order evidence in a temporary directory, then compare bytes |
| make order-checks | Node 18+ and the native toolchain | Run both targets above, recompile the startup profile, audit every trial and repeat the grade and timing study |
| make mapping | Node 18+ | Infer 23 roles, enumerate tied bindings, verify the question bound and compare readings over complete native histories |
| make ticket-demo | Node 22+ | Recompile imported examples, run mapping and order demos, check identity, source decisions and negative controls |
| make ticket-exports | Node 22+ | Rebuild the three original portable HTML and Node tests and evidence, then compare bytes |
| make ticket-checks | None | Run 1,056 extra native comparisons and check a separate correction on the original tape |
| make restart-demo | Node 22+ | Reproduce five minimized resets, apply each patch and check a communication outage |
| make restart-proof | None | Enumerate the marker formulas through 64 and test the three six-part decoders in compiled code |
| make restart-projects | None | Compile ten full IEC task models and verify simulated retention behavior |
| make restarts | Node 22+ | Regenerate the restart panels, process experiments, timing neighbors and separate line |
| make restart-parity | Node 22+ | Match all 14,400 closed loops and 5,042,608 boundary probes to the native records |
| make robot-readback | None | Independently decode MCAP and compare two recorded Gazebo playback runs, ROS and MoveIt |

## Operator build

The single file under output contains 35 distinct compiled function blocks including the camera and restart variants, the native plant compiled for WebAssembly, the parametric scene and the downloadable record set. For local .st files the [declaration adapter](import.md) and bounded compiler emit a separate WebAssembly scan module. Plain scenario JSON and self-contained regressions can be reopened offline. A [Timing lab download](replay.md) includes both line configurations and a complete set of rule outcomes. A [Camera lab download](inspection.md) includes every output change. Its independent checker reconstructs the image and motion from those changes. Use the CLI on trusted local ST for changes.

Set WASI_CC to the SDK's clang. The builder retains each generated data layout and function body. Each program has its own type, initializer and scan wrapper. The eight examples use one 14-input, 9-output interface. The freestanding plant module has no imports. For local Structured Text the scan callback temporarily occupies one reserved table slot. The ordinary scan module imports the process memory alone. Instrumented replays use private memory and a scalar observer, and must reproduce every original output. The motion comparison cross-checks the display and robot limits on a separate sweep. A new IEC type or function requires a deliberate port and new parity checks. The generated bundle can be run without the SDK. The parity check compares every row and event on 16 archived runs and 940 additional native and WebAssembly runs.

The optional DOM test uses linkedom's worker module. Set DOM_MODULE to an absolute worker.js path for a local source checkout. It exercises the packaged scripts, controls and canvases without launching a browser. It cannot establish CSS layout or compatibility in a particular browser. The separate browser test was not validated on the build host.

## Reproducibility and trust

- The project does not sign releases. Integrity checks detect drift relative to trusted code. Run only native source and scripts you trust. No controller is connected to production equipment.
- The native compiler build handles the location declaration in Apple's Bison 2.3 by moving it to the generated parser header. Newer generators use the original grammar. Upstream checkouts and generated binaries stay outside Git.
- A job can report no discovery or exhaust its edit grammar. Neither state is an acceptance decision. The command in checks.job runs separately on the original source and the generated evidence. Every diff is checked against the intended ST file. For an archived case, checks.candidate verifies a new hand edit without accepting any replacement for the requirements.
- Withhold the seed until the edit is frozen if you want a fresh test. The stored controls include a ticket-specific workaround that passed the original and failed only two of 76 reserved jobs. This is why replay alone is insufficient.
- Timings, editable geometry, ideal circuit simulations, and bag contents are distinct from physical measurements. There is no hardware-in-the-loop record.
