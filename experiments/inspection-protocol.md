# Can the PLC tell which tray is correct?

## Reason for a separate test

The existing camera faults only delay or remove a verdict. We now ask what happens if a completed verdict has the wrong value. This is a new, simulated sensing assumption. The previous studies and their pass counts stay fixed. This plan is recorded locally before running the comparisons.

## Intervention and controllers

Use both already repaired receipt designs at revision f44d6f3b. Give their compiled blocks just the same 14 inputs. For a completed inspection, complement the delivered reject bit if the original sample time is in one specified half-open interval. Every scan using that sample sees the same substitution. Neither completion, physical disposition nor the receipt channel is changed. No signal is added to the controller. The checker retains the original work order and requirements. The corrupted interval gives no extra time credit.

A design envelope allows one interval of 1 through 8 integer milliseconds per job. Its duration is a modeling choice. The receiver allows an image aged up to and including 42 ms. Two wrong observations from this one interval can be at most 7 + 42 = 49 ms apart. Compare these four programs.

1. **Immediate** retains the previously repaired source.
2. **Two scans** requires a matching verdict for the same ticket on a later eligible scan at least one task period later.
3. **Uniform** requires 13 elapsed periods. This covers 50 ms even at the minimum 4 ms task period.
4. **Timed** requires the smallest integer number of elapsed periods spanning at least 50 ms at the configured period. Compute the constant when generating the ST. No fitting or retuning is allowed from outcomes.

An eligible observation is fresh, permitted, inspected, seated, present at the photoeye and outside transfer, with a positive current ticket. Count elapsed periods from the first observation of this ticket and verdict. Reset on a changed observed ticket or verdict. Never release a request based on an unavailable current observation. Preserve the original pickup and ledger conditions. Compare the time cost even on clean jobs.

## Mechanism checks

Use a one-piece reject job with 5 ms scans, 20 ms sampling, zero input delay and 1 ms output delay. Try a one-millisecond substitution at the first delivered completed verdict. Compare the entire PLC input and output tape with a healthy good piece. Check the same tape under the edit and also its new closed loop. Test whether an extra observation can separate the jobs. Include a persistent inverted verdict as a boundary case. There is no expectation of successful classification when the two physical truths remain indistinguishable. Record any such failure as a failure.

Test the integer endpoint with 7 ms scans, 7 ms sampling, zero delays and a one-piece reject order. Use an 8 ms substitution starting at the first delivered completed sample and suppress link samples from 8 through 68 ms after that sample. Compare a 49 ms wait with the rule spanning at least 50 ms. Keep this constructed test outside the panel.

## Matched panel

Cross all task periods 4 through 25 ms, two loads, two motion laws and two controller designs. For each period p and load index j in 0,1, use Python Random(273019 + 337*p + 13*j). Draw bus period 3–20, input latency 0–14, output latency 0–12, sampling phase 0–8, coast 10–30 and dwell 30–61 in that order, all independent inclusive integers. Set belt speed and service time to (1050, 370) or (800, 465) in mm/s and ms respectively. Use RGR for even p+j and GRG otherwise. Include a 61 ms interruption at 1,123 ms in every job.

Use the first fresh, permitted scan with the first ticket seated, stopped, inspected, present at the beam and outside transfer on the immediate program. Let s be its original sample time. This controlled probe targets a consequential input. It cannot estimate the frequency of natural measurement errors. Fix the same s for the original and all edits. Require the observed sample to be identical up to and including this scan apart from the injected bit. Report any departure.

Each of the 176 settings has five conditions. Keep an unmodified control. Inject a single 1 ms pulse, an 8 ms burst, a link outage on [s+8,s+69) alone, and the burst plus that outage. Compare each condition across all four rules, counting failures on the unmodified and outage-only controls as well. A failure of any original requirement prevents acceptance. Record individual violations, wrong physical routes, deadlines, final counts, successful completion times and trace hashes. Report exact counts and paired timing differences, with no inference to a population. In a separate test apply the timed rule to the 268 reserved scenarios produced by paired(619447,16) for each controller design. Do not feed those observations into the generator.

## Double check

Use a separate checker to replay the controller outputs through the unaltered plant, reconstruct the sensor substitution at the actual sample times and feed that input tape through a newly initialized compiled block. Check all inputs, outputs, motion and physical events, and apply the pinned independent contract. The checker can catch a wrong intervention point or mismatched loop. It shares the underlying plant and compiler. No result establishes device behavior, hardware reliability or a physical safeguard.
