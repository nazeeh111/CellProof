# Reproduce the timing study

## Results from the archive

Run the following from the repository root with Python 3.10 or later. No solver or compiler is needed to summarize the saved observations.

~~~sh
make report
diff results/summary.csv out/report/summary.csv
diff results/comparison.json out/report/comparison.json
diff results/campaigns.csv out/report/campaigns.csv
~~~

The [raw archive](../results/raw) contains one gzip-compressed discovery file and one independent audit per profile, the environment description and the unique submitted ST content. Each audit has a digest of its discovery input. The report rechecks those digests, case pairing and submitted source contents. Repeated qualification of a given source within one profile is charged to every user and stored once.

## Clean repetition

The [second archive](../results/repeat) was generated in a clean checkout of [the original study revision](https://github.com/nazeeh111/CellProof/commit/0ff4ef0b2a83e9c76ad39a5dcbd74b485affceb4). It includes the full raw inputs, proposals, audits and separate host costs. Run `make repeat` to compare both archives and rebuild the second report. This reads saved records. Run `make study` in a new output directory to perform a fresh experiment.

The [comparison receipt](../results/repeat/replication.json) covers every campaign. The comparator validates each audit against its own discovery input and each proposed program against its content digest. It then excludes measured host durations in nanoseconds and the enclosing discovery digest. All simulated times, test choices, traces reported by digest, contract results, edits, work counts and outcomes match. A separate test compares every campaign column while allowing only the eleven named host-time fields to vary.

| Median charged time among successes | Joint | Collapsed |
|---|---:|---:|
| First run | 2.34 s | 2.26 s |
| Clean repetition | 5.01 s | 5.02 s |

The machine also handled other work. The repeated run measures reproducibility on the same host and toolchain. It supplies neither an independent plant model nor another 24 profiles for inference. The order of the timing medians reversed. The missed-repair counts stayed fixed at 146 and 187.

## New runs

Install the native build requirements in the main README and put Z3 4.15.5 on PATH or set the `Z3` environment variable to its executable. Solver model choices may depend on version. The first command below runs the entire experiment. The second is a separate exhaustive placement sweep.

~~~sh
make study STUDY_DIR=out/study
make windows
~~~

The study executes all 3,360 campaigns, evaluates them in a separate process, regenerates the tables and compares the choices, timings in simulation, failures, candidate sources and decisions with the archive. It excludes host duration measurements and their enclosing digests from the comparison. A full rerun can take time. Use a new directory for a fresh run. Completed profile files serve as checkpoints. The audit checks the input digest before reusing a profile. Do not mix directories from different revisions.

For one reproducibility check, run these commands instead.

~~~sh
make bootstrap
python3 -m experiments.study --n 1 --out out/one
python3 -m checks.study --out out/one
python3 -m checks.replication out/one --allow-partial
~~~

## Reading a row

A profile fixes the line, lot and clocks. A campaign combines that profile with a policy, a controller and one of five model views. Each receives one nominal calibration and 14 disturbances, with one independent reference execution of each. Reference outcomes never feed the next disturbance selection. The scorer considers only the first matching consequential signature for repair. All 14 proposals are retained. These are the main [campaign columns](../results/campaigns.csv).

| Field | Meaning |
|---|---|
| first_alert | First model alert. Zero means calibration, −1 means none. |
| confirmed, accepted | A matching reference witness, then an edit passing the independent requirements. |
| capped | First qualifying witness index. A miss costs 15. Lower is better. |
| strict, first_only | Acceptance and score when only the first model alert may transfer. |
| false_assurance | No alert in the model search although the original fails at least one reserved job. |
| model_false_clear | Count of disturbed cases with no model alert but a reference alert on the same input. |
| discovery_contract_negative_alerts | Screen-negative model runs that fail the independent contract. The reference column uses the other execution. |
| missed | The original fails a reserved job but this campaign has no accepted repair. |
| coverage_pct | Fraction of 39 named behavioral features seen during disturbance tests. Includes fault families. |
| useful_rate | Average completed pieces per simulated second on reference disturbances, with zero credit for any contract violation. |
| throughput | Pieces per simulated second to final return on the repaired witness, zero for misses. Summary throughput is conditional on success. |
| calls, sim_ms | Complete simulations and summed horizons through decision, including qualification. Frozen-tape work is listed separately. |
| search_ms, reference_ms | Full-budget charged host time in each model. |
| cost_ms | Charged prefix, reduction, proposal, tape and qualification time. Includes shared work. No human time. |
| at120, at140 | An accepted result reached within the respective total simulation-call limits. |

The case index counts both successes and misses. Of the 672 paired jobs, 466 succeeded in both views, 60 in joint alone, 19 in collapsed alone and 127 in neither. Out of 565 net index points gained by joint, 441 come from asymmetric completion. The 95% interval uses 10,000 resamples of whole profiles. Controllers, clocks within a profile, and scans are not independent replicates.

## Reading one failure

Pick an accepted row in [campaigns.csv](../results/campaigns.csv). Use its profile, project, method and view in that order. These commands extract a restart failure on a faster line whose first piece is a reject.

~~~sh
make bootstrap tcp
python3 -m checks.witnesses extract 1200 restart adaptive joint --wire
python3 -m cellproof replay --case out/1200-restart-adaptive-joint/studio.json
python3 -m cellproof replay --project restart --case out/1200-restart-adaptive-joint/restart/minimal.json
~~~

This selects proposal 7. At 756 ms, the original credits a second reject with only one release. Both programs finish at 2,255 ms. The extracted folder contains the selected input and traces, controller-only patch, proposed ST, one-factor interventions, reduced replay and independent verdict. With `--wire` it also includes both captures. Open studio.json using **Open scenario** in the offline studio. The replay uses that input. The library's static diagnosis remains attached to the canonical scenario. Read the extracted diagnosis.json for the selected campaign.

The extractor reads the compressed trial and its linked audit, verifies the entry digest and proposal, and runs the original reserved suite. It leaves existing results intact. Use `--out` with a new directory to repeat the extraction. A miss has no accepted diagnosis. When the accepted index is zero the failure is already present during calibration.

Run `make minima` to recheck all archived reductions. Across 2,469 accepted jobs there are [1,184 distinct controller, reduced scenario and signature combinations](../results/minima.json). Each reduced input reproduces a contract violation and the edited source passes. None of 2,409 valid elementary reductions retains its discovery signature. This check reuses the original monitor for the signature, implements the neighborhood separately and invokes the independent contract to judge the programs. It does not promise a globally shortest input.

## Threats to interpretation

The joint view has exact knowledge of the nominal simulation. The mismatch law changes several dynamics together. The symbolic policy solves timing constraints on a nominal path. The coverage policy mutates inputs with novel observer states. The adaptive policy deliberately targets known operating phases before it learns from feedback. The suite cannot rank full industrial testing tools or establish plant failure prevalence. The [protocol](../experiments/protocol.md) records the calibration correction and pilot run.

## Post hoc transfer check

An accepted repair can keep working when the failure that motivated it no longer occurs. Run `make transfer` to test this distinction. The command reads only the two primary views, verifies the entry trace and accepted source, then replaces the nominal plant with the alternate law. It uses the original work order, nominal clock settings, fault kind, start, duration and candidate. It never searches again. The alternate law changes realized timing, including packet arrival.

In the [record for every job](../results/transfer.csv), a retained witness requires all three conditions.

1. The original violates at least one rule in the independent contract.
2. The discovery monitor still reports the selected failure category.
3. The edited program passes the contract.

An unaccepted job has no selected edit to test. Its replay fields are blank and its retained value is zero. The [totals](../results/transfer.json) have two useful denominators.

| Result under alternate dynamics | Joint | Collapsed |
|---|---:|---:|
| Jobs in the original comparison | 672 | 672 |
| Accepted before the swap | 526 | 485 |
| Original still fails the contract | 422 | 400 |
| Same signature, failing original and passing edit | 412 | 388 |
| Retained out of 466 accepted in both views | 385 | 374 |

All tested edits passed. In 358 of the 466 common successes both witnesses survived, 27 survived only for joint, 16 only for collapsed and 65 for neither. The two views can select different disturbances. The restart subset illustrates the danger of transferring an exact time. Joint kept 7 of 43 witnesses while collapsed kept 15 of 39. These conditional counts do not estimate how well either policy would discover new failures on the alternate law.

## A second receipt mechanism

The [edge controller](../examples/edge.st) is a separate construction. It waits for two consecutive stopped observations and credits changes in the receipt register. It copies that register even when accounting is inhibited. A pause on the scan where a new ID arrives consumes the change before it can be booked. The [edit](../evidence/edge/combined.patch) advances this memory only on a permitted fresh scan.

The standard commissioning command found no failure in 58 jobs. With `--transitions` it first observes input changes in an ordinary run. It places a one-scan pause at each change, one scan earlier and one scan later, removing duplicate placements. This added 49 jobs here. The [first failing run](../evidence/edge/step-01) had one physical release at 564 ms, a new receipt at 580 ms and the first missing credit at 590 ms. The discovery screen reports a final mismatch at 4,950 ms. The independent checker and the studio can localize the earlier missed update.

Use fresh output directories for the two searches.

~~~sh
python3 -m cellproof.commission examples/edge.st --out out/ordinary
python3 -m cellproof.commission examples/edge.st --transitions --out out/transitions
python3 -m checks.job examples/edge.st out/transitions --seed 1797442087
python3 -m checks.candidate out/transitions/proposed.st --project edge --seed 1412705261 --rounds 16
make edges
~~~

The [184 jobs](../evidence/edge-verdict.json) cover 107 development cases, one reduced case and 76 reserved scenarios. The [fresh review](../evidence/edge-review.json) used the original, the reduction and 268 independently generated scenarios. Each checker runs separately after the edit is fixed.

Finally, `make edges` observes the first receipt scan for each of three pieces on all 24 profiles under both laws. It pauses for 1 ms on that scan or one scan to either side. The [432 rows](../results/receipt-edges.csv) include 144 missed credits for the coincident pauses and none for the 288 neighbors. All 432 corrected runs preserve the commands, physical histories and sampled inputs. The second design, its extra edit rule and its targeted tests were developed after the main experiment. They have no effect on its budgets or statistics.
