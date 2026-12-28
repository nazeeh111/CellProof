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

Use a trial's project name to select the source. Replace the reference profile's fault list with the chosen test's kind, at and span. Its original trace digest, reduced replay, source digest and per-stage costs are in the proposal object. The audit supplies both model and reference contract outcomes, closed-loop and tape checks and the reserved suite. The [seven canonical incidents](../evidence/incidents) store full traces and readable patches for each distinct specimen. All submitted edits in this study share a single corrected source. The mixed-controller example is a separate demonstration.

## Threats to interpretation

The joint view has exact knowledge of the nominal simulation. The mismatch law changes several dynamics together. The symbolic policy solves timing constraints on a nominal path. The coverage policy mutates inputs with novel observer states. The adaptive policy deliberately targets known operating phases before it learns from feedback. The suite cannot rank full industrial testing tools or establish plant failure prevalence. The [protocol](../experiments/protocol.md) records the calibration correction and pilot run.
