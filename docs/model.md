# Cell, trace and acceptance semantics

## What executes

[SortCell](../controllers/Cell.st) is a cyclic IEC 61131-3 Structured Text function block. MATIEC translates it to C. A native harness initializes one instance per replay, loads 14 inputs, executes its generated body once per scan and reads 9 outputs. The harness supplies the cyclic task. No Python emulation of ST runs in parallel. The other six [specimens](../controllers/specimens) are individual source-level fault injections documented in [the corpus generator](../controllers/projects.py). The search receives one source at a time.

Each lot is a string of good and reject pieces in order. A 240 mm conveyor delivers one serialized carrier at a time. The hard stop locates it while rollers can coast. The camera needs an exposure interval. A photoeye and nest switch must concur. The robot holds an accepted ticket, releases it 70% through its service cycle, then returns. A release updates an independent physical bin ledger and a retained last-receipt register. Repeating an already consumed transfer ID does not move another piece. Robot service pauses on lost permission or power. The intended recovery is a warm interruption. Memory loss, nonvolatile persistence, safety stops and an external reset protocol are outside this model.

Each integer millisecond processes the active disturbance mask, pending output delivery, remote sampling, packet delivery, scan when due, then robot and conveyor motion. Physical events at time *t* first affect a sample strictly after *t*. The input sampler and PLC have separate periods. The receiver discards reordered samples and expires an image older than 42 ms. The local permit is direct. Network latency in the model is a configured delay, independent of the time taken to execute the host program. The mismatch plant substitutes velocity-dependent drag, load-dependent slip, ramp acceleration, varying packet latency and service and exposure perturbations.

Time is in ms. Position is in micrometres. Velocity in micrometres/ms has the same numerical value as mm/s. The motion column is robot cycle progress in thousandths. A negative sample age means there is no received frame. A fault mask bit is the index of the kind in [the schema](../cellproof/cases.py). The first ten fields of each trace row are physical and timing data, followed by inputs and outputs with explicit names. Event rows contain time, kind, ID and a kind-specific value such as destination bin, speed or location. The discard event records the old and current sample times.

## Configured task replay

The [standalone configurations](../controllers/README.md) check a second execution path on the eight archived 10 ms jobs. The native program sets the simulated input image on the generated SortCell instance and calls the compiler's configuration entry point. The resource scheduler invokes the Commissioning program, which calls SortCell and increments a private scan counter. The fixture rejects a different compiled task interval and requires exactly one increment per tick. It compares all recorded scans and plant events with the direct function-block path. No external I/O mapping is present. The timing study uses the direct scan harness to vary the scan period without regenerating a configuration per trial.

## Isolated Modbus TCP

lwIP runs entirely in process with its own IPv4 loop interface. The TCP client and server use 127.0.0.1 inside that stack. There is no host listener or attached network interface. Each scan uses unit 1 on port 502 and two transactions. Addresses below are zero-based. All fixture values fit one unsigned 16-bit register.

| Function | Registers | Ordered fields |
|---|---|---|
| 16, write multiple holding registers | 0–13 | permit, valid, beam, seated, moving, image ready, image reject, drive ready, jam, arm ready, busy, receipt reject, part ID, receipt |
| 3, read holding registers | 100–108 | conveyor, servo, pick, divert, ticket, good, scrap, booked ID, phase |

A complete write triggers one native scan. Reading the output image has no side effects. The [capture checker](../checks/packets.py) parses raw IPv4, validates checksums and sequence continuity, reassembles both TCP streams, and checks every Modbus header, transaction, function and register against the native trace. The [captures](../evidence/incidents/restart) have a synthetic TCP clock. They cannot estimate device latency. A process reuses the stack clock across connections. The number of TCP packets carrying only an acknowledgement can vary with earlier connections. Reproduce exact archive packet counts in a fresh process. Every transaction and every register must still match under repeated use. See the [Modbus Organization specifications](https://www.modbus.org/modbus-specifications).

## What constitutes a repair

The [contract](../checks/contract.json) is pinned in the separate auditor. It requires all physical IDs in order, correct bins, a timely return to idle, exact per-scan credit, valid pick conditions and inhibition on stale or paused scans. The time allowance is 1,200 ms per workpiece plus 150 ms and at most 900 ms of unioned fault duration, bounded by the replay horizon. The checker runs the full horizon even on success. None of these bounds are industrial guarantees.

A reduced witness is one-minimal for its discovery signature under deleting any interval, trimming either edge by one ms, or deleting the final piece. It is not a global optimum. Interventions vary one factor. They show sensitivity within the model and cannot uniquely identify a real incident. The checker compares both native traces with archived evidence, reruns the recorded inputs without plant feedback and executes the edited closed loop. For the receipt repair both complete plant event histories and input tapes must match. Other repairs can change the trajectory, so replaying frozen inputs measures changed decisions only. Recovery is checked in a new closed-loop run.

The proposer only tries a small, explicit set of guard, branch and assignment edits. The checker shares the compiler and twin but has its own specification and bookkeeping. Source and evidence digests detect drift within a trusted checkout. They are not a signature or a proof of correctness.
