# Replaying controller failures after a line change

[Read the eight-page paper](../../output/pdf/sensor-replay.pdf) · [Download the LaTeX bundle](../../output/sensor-replay-arxiv.zip) · [Reproduce the comparison](../../docs/replay.md) · [Browse the audit](../../results/retime/audit.csv)

The study asks whether a recorded test still exposes a failure after line motion and controller timing change. It compares three one-shot triggers on 840 previously selected cases. The analysis of pulse equivalence and the revised optical diagnosis are follow-ups motivated by losses in this comparison. The [analysis plan](../../experiments/replay-protocol.md) covers the trigger comparison. The [earlier paper](../README.md) covers discovery and repair budgets.

Run `make replay-paper` at the repository root. The builder regenerates tables and plots from the audit, validates numerical checks, packages only `main.tex` and `tables.tex`, extracts the archive, runs pdfLaTeX three times with shell escape disabled and renders every page. For an independent build, unzip the submission archive into an empty directory and run `pdflatex -no-shell-escape -halt-on-error main.tex` three times. It requires no external graphics, custom class or bibliography run. This is a submission package. There is no claim of submission or peer review.

## Reference checks

The numbered references can be checked directly against these records. The empirical counts in the article come from the shipped executions.

1. [Earlier controller study and archived revision](https://github.com/nazeeh111/CellProof/blob/623a7ecc0302719d7c80957fa5e925af699df6bc/output/pdf/timing-repair.pdf)
2. [Rösch, Tikhonov, Schütz and Vogel-Heuser on timing diagrams and PLC fault tests, Technical University of Munich](https://portal.fis.tum.de/en/publications/model-based-testing-of-plc-software-test-of-plants-reliability-by/)
3. [Bartocci, Mariani, Ničković and Yadav on FIM, TU Wien author copy](https://www.tuwien.at/doc/res/wp-content/uploads/2023/05/fim-fault-injection-and-mutation-for-simulink.pdf)
4. [MathWorks on time and condition triggers in Simulink Fault Analyzer](https://www.mathworks.com/help/fault-analyzer/ug/fault-properties.html)
5. [Fremont and colleagues on Scenic, publisher record](https://link.springer.com/article/10.1007/s10994-021-06120-5) and [behavior interrupts in the manuscript](https://arxiv.org/pdf/2010.06580#page=15)
6. [Donzé and Maler on robustness of temporal logic, Verimag](https://www-verimag.imag.fr/details.html?lang=&pub_id=DBLP%3Aconf%2Fformats%2FDonzeM10)
7. [Mancini, Melatti and Tronci on optimizing simulation campaigns, author manuscript](https://arxiv.org/abs/2307.15383) and [IEEE record](https://doi.org/10.1109/TSE.2023.3298432)
8. [Dao, Lin and Mishchenko on fault equivalence in circuit verification, author copy](https://people.eecs.berkeley.edu/~alanmi/publications/2018/tcad18_fault.pdf)
