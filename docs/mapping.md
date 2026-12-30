# Find the signal that hides a wrong credit

In [SortLane](../examples/independent/SortLane.st), three integers look like a receipt ID when the controller starts. Any one of them passes two healthy orders. A one-millisecond pause tells a different story.

| Observation | Before | At 1,240 ms | Next scan |
|---|---:|---:|---:|
| Posted ticket, `nLastPosted` | 1 | **1** | 2 |
| Internal cursor, `cursor` | 1 | 2 | 2 |
| Cached receipt, `lastImage` | 1 | 2 | 2 |

The robot has released ticket 2. Its bin increment is correct. With the internal cursor as the monitored signal, the very same faulty program passes the entire run. The monitor has to follow what the downstream system actually reads. No analysis of the controller alone can establish that external connection.

## Try the guided setup

Open [the offline studio](../output/CellProof.html) locally. Choose **Import ST → Unknown terminals**. This opens the timer example with an empty map. An example terminal list appears above the questions. The probe reads the declarations and executes the program. It gets no names as hints, no completed map and no terminal list.

| The guide asks about | Choose | Why |
|---|---|---|
| Good count | Normalmenge | This counter records accepted pieces. |
| Run permitted | Sperre · inverted | This contact inhibits the line. |
| Fresh bus image | KeineDaten · inverted | A high value indicates stale data. |
| Drive ready | BandFehler · inverted | A high value indicates a drive fault. |
| Photoeye | Licht | This is the beam at the stop. |
| Inspection ready | Geprueft | Inspection has completed. |
| Credited ticket | Meldung | This is the field the panel reads. |

Choose **I know a different signal** to answer from another part of the terminal list. The guide preserves all compatible assignments. The last question compares the three possible readings on one recording. After an 11 ms pause, the physical release is ticket 3 but the panel shows 2 at 1,900 ms. Check that Wartung is held at zero, review all 23 assignments and choose **Apply reviewed map**. Then choose **Save map** and **Find wrong credit**. The reduced order is GRG. The [generated regression](../output/regressions/Weiche-pause.html) lets you check a copy of your fix.

For your own controller, drop the unmodified file into the studio. Open **Review signal assignments → Infer from behavior**. Select the real scan period and order before probing if they differ from the defaults. An optional shortcut keeps your existing assignments except the credited ID. It can preserve a bad assumption. Check every suggested terminal, including active-low contacts, against the real signal list.

**A matching response is a hypothesis.** The probes are artificial first scans. Some input combinations are impossible on an operating line. The guide uses an isolated WebAssembly instance and resets all globals, timing state and standard block internals between probes. It issues no device writes. Your current map stays unchanged until you apply the reviewed proposal. Two healthy orders on different plant laws must pass before that button appears. A failed healthy order is a reason to inspect the program and wiring. A successful one still needs a timing regression.

## When the shortcut applies

The [usual importer](import.md) supports a wider set of controllers. This shortcut targets one serial sorter with two integer inputs and 12 to 14 Boolean inputs, including extra enables or fixed contacts. One integer is the current ticket, the other the latest physical receipt. Output roles can include written locals. The response model assumes immediate behavior on the first scan.

- Permission and a fresh image enable the cell. Any additional common inhibit is clear. An enabled, ready robot is powered.
- With the robot free and a piece present, the conveyor runs if the drive is healthy, the line is clear and the piece has yet to seat. A pick requires a ready robot, the beam, a seated piece, a stopped belt and completed inspection. The requested ID follows the pick. The route follows its inspection.
- The free, enabled cell signals idle when empty. Either a Boolean flag or numeric phase 5 can indicate idle.
- A visible nonzero receipt under the enable condition produces exactly one increment for the indicated bin and publishes that ticket. Reset counters start at zero.

The first-scan engine tries all Boolean patterns and four ID pairs in declaration order, (0, 0), (2, 0), (0, 3) and (4, 6). It finds the required high and low bits shared by every image that asserts a contact. If there are d remaining free bits, the assertion must cover all 2 to the power d possible patterns. Even one missing image disqualifies that conjunction. Integer outputs must also return the specified values. Only complete matches enter the guide.

The limit is 64 candidate outputs, 160 scalar fields, 250,000 search steps and 2,048 maps. A limit or an unmatched profile leaves the existing wiring intact. After a failed first scan, **Probe after startup** can present an empty ID pair for one to eight scans with the same Boolean pattern before measuring. See the [startup example](orders.md) for signed command aliases and a case where the cold profile must abstain. For other start sequences, preloaded counters or different timing conventions, keep the manual assignments. **Test remaining choices** can still try up to 192 compatible bindings on two simulated jobs.

## Where the questions come from

| Source and raw results | Synthetic first scans | Common roles | Matching maps | Default questions | Minimum worst case |
|---|---:|---:|---:|---:|---:|
| [ParcelStation](../results/mapping/ParcelStation.json) | 16,384 | 12 | 144 | 6 | 6 |
| [SortLane](../results/mapping/SortLane.json) | 16,384 | 12 | 144 | 6 | 6 |
| [Weiche](../results/mapping/Weiche.json) | 32,768 | 12 | 432 | 7 | 7 |

The example contacts form groups. Swapping permission and fresh data leaves their conjunction unchanged. The drive uses two signed conditions, and the grip uses three interchangeable signed sensor tests. A counter swap requires reversing the delivered-bin flag. Three observation fields agree at reset. The timed example also has a third common inhibit. These are correlated alternatives. Arbitrarily combining the choices from different rows can produce invalid wiring.

For each example a [separate calculation](../checks/mapping.py) tries every single-role question at every reachable subset of maps. It minimizes the largest number of additional answers required on any branch. A question gives the signed terminal for one role, or the value of one input already known to be unused. The [tests](../tests/inference.mjs) also enumerate the expected signed permutations and compare the full set. The bound assumes no other information. It measures neither clicks nor human time. A saved assignment or a diagram that reveals several roles together can resolve the same map sooner.

Each result contains the common signals, possible readings, two controls and the complete candidate relation. In `inference.joint.rows`, read columns in the order in `joint.roles`. Each number is a zero-based index into that role's `uncertain` array. The final column indexes `joint.constants`. The Python verifier reports the minimum number of questions for up to 2,048 maps and 50,000 visited subsets. Exhausting that budget yields no optimum. The separate native check instantiates the reviewed map afresh for all 4,096 logical patterns and all 49 pairs of ticket IDs from zero through six. The table digest covers the 14 inputs followed by the nine outputs as bytes in ascending lexicographic input order. Phase is reduced to the idle predicate.

## Reproduce the comparison

The source CLI needs Node 18 or newer. Omit the final JSON argument to inspect the candidate set without a prior map. With an existing map, the CLI also compares the possible credit fields at the default clocks. A successful command means the report was produced. Inspect `review.matches`, the two controls and the actual observed field.

~~~sh
node tools/regression.mjs infer examples/independent/Weiche.st
node tools/regression.mjs infer examples/independent/Weiche.st examples/independent/Weiche-signals.json
node tools/regression.mjs infer examples/independent/startup/FirstCycle/FirstCycle.st --empty-scans 1
~~~

For a **trusted** controller, the native checker uses MATIEC to test the reviewed map and recompile each disputed observation independently. It checks the true release and recomputes the verdict. Every plant event, input and other output must agree. Native compilation is only for source you trust.

~~~sh
make bootstrap
python3 -m checks.mapping examples/independent/Weiche.st examples/independent/Weiche-signals.json
make mapping
~~~

The full controller regression remains a separate [acceptance test](import.md). The three examples were written for this project. The analysis is retrospective, simulated and confined to this response model. It gives no assurance about physical wiring or safety.
