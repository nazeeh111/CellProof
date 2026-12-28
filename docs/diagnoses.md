# Reading the counterexamples

The incident folders contain the complete input and output tape, the reduced job, single-factor interventions and a controller-only diff. The following are observations in this simulator. The disambiguating evidence is as important as the failure label.

| Incident | Two plausible explanations | What distinguishes them here |
|---|---|---|
| [Restart](../evidence/incidents/restart) | A second physical release or repeated credit for the same release | The only deposit before the alert is ticket 1 at 554 ms. The paused scan clears the credit cursor. Receipt 1 is still present on the first enabled scan at 1,070 ms. The patch changes no physical events. |
| [Beam](../evidence/incidents/beam) | A seated carrier that slipped or a premature photoeye request | The attempted grip at 113 ms finds the carrier at 95.5 mm, far short of the 240 mm stop. The nest has not confirmed. Removing the optical disturbance removes the empty attempt. |
| [Brake](../evidence/incidents/brake) | A late motion report or a genuinely moving roller | The independent plant log records 700 mm/s at the actual pickup at 323 ms. The exception allows elapsed scans to replace the stopped input. |
| [Jam](../evidence/incidents/jam) | A continuing obstruction or a latch with an impossible release | The input has recovered but the drive waits for an empty slot, which requires the outstanding carrier to move. Two pieces finish. Release on drive availability restores the third. |
| [Servo](../evidence/incidents/servo) | A missing actuator or an unreleased hold | Readiness returns while the robot remains busy. The hold waits for idle and prevents the busy transfer from finishing. Changing the service duration can move the outage outside that phase. |
| [Vision](../evidence/incidents/vision) | A good inspection or a missing verdict interpreted as good | The original grip precedes a completed exposure. The absence of a reject bit is ambiguous. Removing the timer bypass requires a completed image. |
| [Network](../evidence/incidents/network) | An up-to-date moving image or continued motion from an expired image | At 150 ms the last sample is 52 ms old against a 42 ms expiry. The motion exception still allows output. A single link-loss interval suffices. |

See also the [reset hidden by correct totals](recovery.md). The two-piece witness changes just one booked ID on one scan.

## A different controller can lose a count

In the [missed-receipt trace](../evidence/edge/step-01), an absent drop and an unobserved receipt are both plausible at first. The independent log shows that ticket 1 reached its bin at 564 ms. The input register shows the new ID at 580 ms during a pause. At 590 ms it is still there, yet the controller leaves the booked ID at zero. Its change detector consumed the receipt while accounting was disabled. Waiting to update this memory fixes the ledger without changing the physical sequence. Compare the [single-factor interventions](../evidence/edge/step-01/interventions.json) with the [guard change](../evidence/edge/step-01/change.patch).

## What a reduction means

The reducer preserves a failure category. It can move the first failing millisecond or expose the same category on another ticket. One-minimal means that deleting any one interval, trimming either edge by one millisecond, or dropping the final piece cannot retain that category. Clock settings are held fixed. A different phase or a different workload could still produce a shorter example.

The studio's timing map gives a second way to investigate this distinction. It enumerates all integer starts from 0 through 2,000 ms for a 65 ms pause on the same three-piece lot. The joint and synchronous rows differ in only three total alerts, yet 313 placements switch outcome. The [raw placement records](../results/windows) include the time of the first credit error, final counts and whether the two physical histories matched.

## When a photoeye fault looks like braking

A moving pickup has two plausible causes in this cell. A timer can bypass the stopped input, or an earlier sensor image can request a pickup before seating. The [1 ms optical case](../examples/coasting-eye.json) distinguishes them.

| Time in ms | Recorded observation |
|---:|---|
| 268 | The sample shows an active eye, no seat and no verdict for ticket 1. |
| 284 | The carrier reaches the stop. The rollers are still moving. |
| 285 | The scan uses the 268 ms image and requests a pickup. |
| 289 | The request arrives after a 4 ms transport delay. The robot takes a reject to the good tray before inspection. |

The original finishes all three transfers with two good and one reject. The work order calls for one good and two rejects. Checking the total alone would miss the error.

The [localizer](../cellproof/dispatch.py) subtracts the output transport delay and finds the last scan that could have reached the robot. It checks the ticket, command, freshness, seat and actual grip before offering the [branch removal](../evidence/optical/beam/controller.patch). Removing the pulse also clears the symptom. Shortening the scan or eliminating propagation delay moves the attempt earlier and produces an empty grip. These [interventions](../evidence/optical/beam/diagnosis.json) help distinguish a speculative request from slow braking. A separate [brake control](../evidence/optical/dispatch.json) already has a seated input and retains the timer diagnosis.

Run `make optical` for the [one-piece witness](../evidence/optical/beam/minimal.json), original input replay and paired qualification. The [pulse experiment](replay.md#enumerate-only-distinguishable-pulses) shows where this symptom occurs.
