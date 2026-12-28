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

## A different controller can lose a count

In the [missed-receipt trace](../evidence/edge/step-01), an absent drop and an unobserved receipt are both plausible at first. The independent log shows that ticket 1 reached its bin at 564 ms. The input register shows the new ID at 580 ms during a pause. At 590 ms it is still there, yet the controller leaves the booked ID at zero. Its change detector consumed the receipt while accounting was disabled. Waiting to update this memory fixes the ledger without changing the physical sequence. Compare the [single-factor interventions](../evidence/edge/step-01/interventions.json) with the [guard change](../evidence/edge/step-01/change.patch).

## What a reduction means

The reducer preserves a failure category. It can move the first failing millisecond or expose the same category on another ticket. One-minimal means that deleting any one interval, trimming either edge by one millisecond, or dropping the final piece cannot retain that category. Clock settings are held fixed. A different phase or a different workload could still produce a shorter example.

The studio's timing map gives a second way to investigate this distinction. It enumerates all integer starts from 0 through 2,000 ms for a 65 ms pause on the same three-piece lot. The joint and synchronous rows differ in only three total alerts, yet 313 placements switch outcome. The [raw placement records](../results/windows) include the time of the first credit error, final counts and whether the two physical histories matched.
