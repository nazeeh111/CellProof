# Restart a controller without restarting the line

Open **Restart** in the [offline studio](../output/CellProof.html). The first order is one good piece. Watch the booking at the selected scan, then move forward once. The same inputs and physical job support a transient accounting failure and a correct finish.

| Time | What the twin and task do |
|---:|---|
| 606 ms | The robot releases ticket 1. |
| 616 ms | The bus samples the new receipt. |
| 623–637 ms | A communication outage blocks sampling. In-flight packets survive. |
| 638 ms | The task receives and credits ticket 1. The input image is 22 ms old. |
| 660 ms | The task restarts. The input image is 44 ms old, past the 42 ms limit. It must preserve the published credit. |
| 682 ms | The next permitted fresh scan masks the error in the delayed-save profile. |
| 736 ms | The robot returns. Both profiles report one good piece. |

In the **Saved one scan late** profile the marker is still zero. A fresh instance has no evidence of the 638 ms credit, so it drops both the good count and the ID. The checker reports A04 even though the final totals agree. Select the four-bit receipt-and-tray profile for an on-time publication. The displayed marker is its value after the scan, before any write delay or truncation. The example is available as an [importable comparison](../examples/restart-blackout.json) and [independent verdict](../evidence/restarts/blackout.json).

## Try another boundary

Drag the cursor, select a colored strip or choose **Use replay settings** to bring in the scenario from the failure library. The compared controllers are the fixed restart designs. Importing another controller does not assign it an invented memory model.

A strip gives independent one-scan probes. Each starts with the reference history up to one cut and compares the next output and marker with the uninterrupted task. The final column gives a complete job after the selected restart. **Restart every positive scan** runs a fresh instance at every tick after initialization. The cursor still selects the readout time. A red mark is an output change, which can be transient. Amber alone means that the stored marker changed without an immediate output difference.

**Export** saves the work order, restart schedule and every change to all nine output words and the marker for all eight profiles. Use **Open scenario** to reconstruct and compare them. For a second implementation, run the native checker on the saved file.

~~~sh
make bootstrap
python3 -m checks.restart_record restart.json --require tray
~~~

The checker rebuilds the plant from recorded commands, uses compiled programs to verify the outputs and markers, and audits each booking against actual releases. It rejects changes to the histories. A failing reference remains a failure. A reset cannot add time to the production deadline.

## How much must survive?

A prefix of an order contains m credited items including r rejects. Good count is m − r. On this single-transfer line the stable receipt is numbered m or m + 1. The tray belongs to that receipt. All other local state can be lost. A tiny marker encodes enough information to restore the old prefix **before** the current permit and freshness rules apply.

| Inputs the decoder can trust | Minimum symbols for a six-piece order | Useful bits | Source |
|---|---:|---:|---|
| No receipt | 28 | 5 | [Full pair](../controllers/restart/blind.st) |
| Receipt number | 13 | 4 | [Count difference](../controllers/restart/number.st) |
| Receipt number and tray | 12 | 4 | [Cyclic count difference](../controllers/restart/tray.st) |

The studio runs 12 histories at the same 3,900 ms cut with the **same fourteen input words**. Each requires a different booking. A three-bit value can distinguish only eight. Ignoring the last tray admits a thirteenth history. With no receiver, all 28 count pairs are possible. See the [witnesses and delayed-write pair](../results/restarts/limits.json) and [compiled enumeration](../evidence/restore-matrix.json).

The marker uses a DINT field. The bit counts above measure information. Allocated PLC memory depends on the implementation. Adjacent bookings differ by one bit, so a mix of old and new bits gives one of those values. The old value can still be wrong. Compare **Already credited** with **Still pending**. A one-scan delay leaves identical available markers, inputs and time at 580 ms. A correct system must report opposite histories. No deterministic decoder can recover both from that information.

This is a model of a task being recreated **between completed scans**, at unchanged clock times. The receiver, physical plant, bus and in-flight commands continue. The correct profiles publish the marker together with the outputs. There is no evidence of that guarantee on a particular device. Cuts during execution, multiple outstanding releases, missed cycles, receiver reset, actual nonvolatile writes and brownouts affecting the whole machine are outside the proof.

## Reproduce the comparison

| Command | What is recomputed |
|---|---|
| `make restart-demo` | [Five minimized failures](../evidence/restarts/diagnoses), controller and storage diffs, alternative explanations and a communications-only witness |
| `make restart-proof` | All 85 legal prefix and receipt tuples × 14,336 input combinations × three compiled decoders |
| `make restart-projects` | Ten [complete periodic IEC task configurations](../output/restart-projects.zip) with an explicit memory fixture |
| `make restart-process` | 45 real software worker instances, 5,190 simulated scans, 10,380 transactions through an isolated lwIP stack |
| `make restarts` | All four checks, the main and reserved panels, near misses, age-limit sweep and separate compliant-stop line |
| `make restart-parity` | Byte-level comparison of the browser traces to the recorded native histories |

The [protocol](../experiments/restart-protocol.md) and [source snapshot](../results/restarts/frozen.json) separate these runs from the matched search study. The [raw records and summaries](../results/restarts) include change lists, digests and one row per closed-loop comparison. Use the standard library gzip reader on each JSONL or CSV file. The primary panel covers 504 orders. The reserved panel adds 396. Each of eight profiles was run on the same 630,326 possible reset boundaries, producing 5,042,608 single-scan probes. The 14,400 complete comparisons use just two schedules per order and profile, once after the last booking or at every positive scan.

Each on-time code matched the reference in its 1,800 complete jobs. Delayed save looked correct on the primary orders but caused four failures on the reserved every-scan schedule. All four ended with correct totals. A [retrospective rule](../cellproof/restart_trigger.py) locates a vulnerable boundary when a fresh, permitted new credit is followed by a paused or stale scan with the same receipt. The [separate communications challenge](../results/restarts/prediction.json) identified 18 such jobs in 264. These are targeted tests with no frequency interpretation.

The [independent line model](../models/line.py) has slip, a settling stop, sampled transport jitter and bin-dependent service. All three on-time codes passed 378 jobs each. A deliberately overloaded case fails the productive deadline. [Results](../results/restarts/line.json) include a second numerical integration check. The C twin remains the ordinary studio engine.

To ask for a repair using a new output directory, run `python3 -m cellproof.restart --bits 4 --image tray --out out/new-resets`. Each diagnosis includes original and proposed ST, a storage profile, a unified patch and full traces. With `--late` or an insufficient bit budget the tool abstains. Holding the same Structured Text and changing only the storage guarantee is a storage proposal. An engineer must independently establish that guarantee. No code is deployed and no physical safeguard is modeled by this experiment.
