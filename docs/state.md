# Move a mistake between two runs

A saved flag might be the reason for a wrong ID, or just something that changes at the same time. The ordinary studio can test the difference using only the two recorded jobs. Run **My controller → One-scan error after packet loss**. Look for **Which stored value carried the error?** and expand the comparison.

| Pre-scan value | Healthy at 1,230 ms | Interrupted at 1,270 ms | Restores the correct ID | Introduces the wrong ID |
|---|---:|---:|---|---|
| ACTIVE | 1 | 0 | No | No |
| SUSPENDED | 0 | 1 | Yes | Yes |

Both fields differ. The program overwrites ACTIVE before its previous value matters. Restoring the healthy SUSPENDED value immediately before the bad scan fixes the credit. In the reverse trial, putting the interrupted value into the healthy history makes that controller credit item 1 instead of item 2. On both full recordings every other output is unchanged.

The [timer example](../evidence/imported/Weiche/state.json) behaves differently. Restoring either the previous clock bit of the rising-edge detector or the timer output clears the bad credit. Putting either one into the control alone cannot induce it. Exchanging both values moves the error in both directions. The [cached example](../evidence/imported/ParcelStation/state.json) and [one-scan example](../evidence/imported/SortLane/state.json) each have a single qualifying field.

## How to check it

For each history the comparison point is just before the first permitted fresh scan for the same released ticket. First reproduce all nine outputs on both complete input recordings. Save the private values at the two matched points. For each subset, start over twice and exchange the values at just those points. An exchange qualifies when it fixes every credited ID in the interrupted job and induces the specified wrong ID in the control. The first output change must be at the matched scan on each side. The other eight outputs must always match that side's original recording.

Only named private scalar fields, standard block Boolean outputs, counter values and remembered edge bits are considered. Exclude mapped signals, I/O, constants, temporaries and clocks. Test every combination by increasing size for up to six differences, stopping after the first successful size. With seven to ten differences the search is limited to singles and pairs. Above ten, only individual differences are tried, up to 24 in identifier order. All equal-size matches remain visible. A trapped comparison or an exhausted budget limits the conclusion.

The experiment never modifies the original file or either simulated closed loop. A synthetic state at one scan may be impossible to reach normally. This is evidence about these two histories. The independent [source edit test](import.md) still requires correct operation with unmodified state.

Run the native experiment on a trusted local file and an exported HTML or JSON regression. The checker rebuilds the closed loops, obtains field names from the source and MATIEC types, and derives every exchanged value from actual execution. No JavaScript or native fragment is loaded from the supplied regression.

~~~sh
make bootstrap
python3 -m checks.state_transfer output/regressions/Weiche-pause.html \
  --original examples/independent/Weiche.st
~~~

The studio's **State comparisons** download and the native result can be compared as JSON values. The native driver uses its own compiled accessors. Each compiler first has to reproduce its unmodified recorded outputs.

## Same observations, different logic

Expand **My controller → Same signals, different causes**. Try the four programs. Each should reduce to the same paused transfer and the same full output history. Look at the sets of private values that move the error both ways.

| Program | Smallest exchange | Number of tied smallest sets |
|---|---:|---:|
| [Logic A](../examples/independent/equal-io/logic-01.st) | 1 | 1 |
| [Logic B](../examples/independent/equal-io/logic-04.st) | 2 | 1 |
| [Logic C](../examples/independent/equal-io/logic-00.st) | 3 | 1 |
| [Logic D](../examples/independent/equal-io/logic-03.st) | 1 | 2 |

All three latches start false and store the same suspension bit at the end of a scan. On normal histories they always agree. A Boolean expression reads them to decide whether to use an older receipt. It must be false at 000 and true at 111. That leaves six truth values unconstrained, or 64 expressions in the generated family. Ordinary I/O alone cannot distinguish them. The ACTIVE bit is a fourth difference and serves as a negative control.

For a subset S of latches, let x have ones at just those positions. The reverse trial creates the fault exactly when the expression is true at x. Restoring the original requires it to be false at the complement of x. This gives an independent prediction for every attempted exchange. It also explains why one-way evidence can be misleading. A change might correct the failed history but be unable to reproduce the error on the control.

Run `make state-challenge` to regenerate all 64 programs. The [protocol](../experiments/state-protocol.md), [state records](../results/state), [separate checker](../checks/state_challenge.py) and [article](../output/pdf/receipt-attribution.pdf) describe the scope. The compressed JSON lines contain the complete ST source, truth vector, exact sets and per-trial outcomes. These are deliberately related test programs.
