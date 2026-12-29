# Restart-state manuscript

This article gives information bounds for a serial two-tray task, checks the six-part implementation and reports failures missed by final totals. It makes no hardware claim. The manuscript is prepared for submission. It has not been submitted or peer reviewed.

- [PDF](../../output/pdf/restart-state.pdf) and [two-file LaTeX bundle](../../output/restart-state-arxiv.zip)
- [Protocol](../../experiments/restart-protocol.md), [input manifest](../../results/restarts/frozen.json) and [uncompressed digest checks](../../tools/restart_data.py)
- [Reproduction commands and limitations](../../docs/restarts.md)

Run `make restart-paper`. The builder regenerates tables from archived results, extracts the archive, runs pdfLaTeX three times with shell escape disabled and renders every page. The algebraic check in `checks/restart_theory.py` covers 64 capacities. Only the six-piece case has compiled and simulated evidence.

## Reference checks

The article distinguishes controller restart planning from persistence and decoding. The author institution lists [Andersson, Lennartson, Falkman and Fabian](https://research.chalmers.se/en/publication/145944). [Witsenhausen](https://ieeexplore.ieee.org/document/1055607/) gives the side-information framework. The [Gray code survey](https://arxiv.org/abs/2202.01280v4) gives background on adjacent labels. USENIX provides the papers and bibliographic records for [Van Der Woude and Hicks](https://www.usenix.org/conference/osdi16/technical-sessions/presentation/vanderwoude) and [Mohan and colleagues](https://www.usenix.org/conference/osdi18/presentation/mohan). These references establish context. The size formulas and conditional recovery arguments are proved in the article.
