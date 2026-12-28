# Can a failure follow the workpiece?

## Question and boundary

Consider a failure that was observed in one simulation and accepted by the original checker. If a controller engineer changes the line settings, can a trigger made solely from the earlier sensor observations repeat the fault more often than the original timestamp? This is a study of repeatability conditional on selection. It cannot measure failure prevalence or time to a first discovery.

This design record precedes the new target runs in the repository history. It is an internal analysis plan. The earlier fixed-time transfer results on the alternate law are already known. The new target line draws and the sensor policies have not been compared on the corpus. The main benchmark, contract, raw observations, transfer results and controller sources at revision 623a7ecc remain frozen.

## Units and design

Use the 24 archived source profiles and all accepted submissions in the joint and collapsed views. A calibration failure without a disturbance is tabulated separately. Collapse duplicate (profile, controller, disturbance kind, onset, duration) selections across policies and views. Give each distinct disturbed case one vote in the main estimate. Keep the origin of every selection. Run every rule on every target. The source work order and choice of controller are fixed.

One trigger is compiled from the recorded source inputs. Only scans strictly earlier than the original injection are available to the compiler. A landmark is the first fresh, permitted scan reporting a particular ticket at a milestone. In increasing priority at the same scan, use current ticket, moving, seated, seated and stopped, seated and inspected, busy, and received. The first six refer to the presented part ID. The receipt uses the reported deposit ID. Zero is never a ticket. Neither internal controller memory, physical positions, future inputs, fault labels nor target outcomes enter the landmark selection.

1. **Clock** keeps the original onset.
2. **Ticket** takes the latest first observation of a current ticket before the onset.
3. **Milestone** takes the latest first observation of any of the seven conditions before onset.

For the two relative rules, save the exact positive delay in milliseconds between the observed landmark and the original onset. Trigger once at the same delay after the first matching observation in the new run. Keep the disturbance kind and width fixed. When no landmark existed on the source, explicitly record a fallback to the clock. A missing landmark on the target or an interval outside the horizon is a miss. There is no retry, resizing, oracle feedback or calibration pass by a policy.

## Targets

- **Retuned**, the primary target. For each profile ID s use Python Random(445613 + 1109 * s). Draw independent inclusive integers in this order for scan [5,18], bus [3,17], input delay [0,14], output delay [0,12], speed [800,1280], coast [10,30], exposure [25,64], service [315,494] and phase [0,8]. Use the alternate dynamical law, including packet jitter and load-dependent slip.
- **Alternate**, the previously studied replacement of the nominal law alone. Check the absolute-time results against the archived transfer rows. Separate any stricter new rejection.
- **Startup**, the original nominal law with a background pause from time zero lasting 80 + (73 * s modulo 181) ms. This known time shift is a diagnostic control. If the two intervals overlap, simulate their union under the original plant rules. Report this family separately.

## Outcome and failure controls

Every policy gets one closed-loop run of the original and one of the frozen edit per target. A separate evaluator also runs the original without the selected injection, checks the edited controller on the exact schedule realized on the original and cross-checks the online observations. These validation calls do not provide feedback to the policy.

A successful reproduction requires a passing unperturbed original on the target, a realized trigger, the original monitor signature, an original violation under the unchanged independent contract and a passing edit at the same realized onset. Run the rule on the edit too. A missing or shifted trigger on the edit earns no credit. A count-only edit must also preserve every physical event and delivered input. Nonpassing controls remain in the denominator. Retain individual rejection reasons, including nonactivation and changes in symptom. Require exact nominal reconstruction and independently verify all target triggers from undisturbed input prefixes. A permanent stop cannot pass the original productive completion requirement.

Report the paired difference in success fraction for milestone minus clock on retuned targets. Use a percentile interval over 10,000 resamples of the 24 source profiles, seed 904213. Count gains, losses and ties. Report the ticket control, other targets, individual specimens and policy-conditioned rates descriptively. Inspect failures and report any policy that loses cases. Also report unweighted profile means and the number of identical simulation inputs avoided by caching. Reusing a repeated execution never creates an extra statistical observation. Do not treat the repeated report, the two source views or the three target families as independent profiles.
