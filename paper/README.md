# Joint timing models for controller fault discovery

[Read the ten-page paper](../output/pdf/timing-repair.pdf) · [Download the source archive](../output/timing-repair-arxiv.zip)

The LaTeX archive contains main.tex and tables.tex at its root. Extract both into a new directory and run pdfLaTeX on main.tex three times. There are no network assets, custom class files, external figures, bibliography passes or shell-escape steps. The default article is unbranded. It is a submission package, with no claim of submission, endorsement or peer review.

The release build regenerates the table cells, timing plot and comparisons from named result fields. It then checks the packaged bytes and compiles the extracted bundle with shell escape disabled. The [build guide](../docs/build.md) covers local regeneration. The correction to nominal calibration and the limitations of the single controller family are documented in the paper and [protocol](../experiments/protocol.md).

## Reference checks

The topic, authors, venue and citation identifiers were checked against primary papers, publishers and author or university records. The list below gives a source for checking each numbered reference.

1. [Lee and Park on virtual commissioning, Journal of Computational Design and Engineering](https://doi.org/10.7315/JCDE.2014.021)
2. [Rösch and Vogel-Heuser on PLC fault injection, Technical University of Munich](https://portal.fis.tum.de/en/publications/a-light-weight-fault-injection-approach-to-test-automated-product/)
3. [He and colleagues on dynamic symbolic execution for Structured Text, Science of Computer Programming](https://www.sciencedirect.com/science/article/pii/S0167642321000010)
4. [Biallas and colleagues on PLC cause localization, IFAC-PapersOnLine](https://www.sciencedirect.com/science/article/pii/S2405896315007156)
5. [Böhme, Pham and Roychoudhury on coverage-guided testing, author's conference paper](https://thuanpv.github.io/publications/CCS16.pdf)
6. [De Moura and Bjørner on Z3, Microsoft Research](https://www.microsoft.com/en-us/research/publication/z3-an-efficient-smt-solver/)
7. [Auer, Cesa-Bianchi and Fischer on finite-time allocation, Machine Learning](https://doi.org/10.1023/A:1013689704352)
8. [Zeller and Hildebrandt on reducing failure-inducing inputs, Saarland University](https://www.st.cs.uni-saarland.de/publications/details/zeller-tse-2002/)
9. [Smith and colleagues on repair overfitting, author's conference paper](https://people.cs.umass.edu/~brun/pubs/pubs/Smith15fse.pdf)

The policy comparison is specific to the four implementations shipped here. None of these references is evidence for the numerical results.

The [companion article](replay/README.md) tests whether an accepted failure can be replayed after the line changes. Its trigger comparison and exhaustive pulse maps use separate data files and a separate LaTeX bundle.

The [inspection study](inspection/README.md) examines wrong but completed camera reports on two previously corrected receipt designs. Its six configured tasks and paired panel are separate from the discovery benchmark.
