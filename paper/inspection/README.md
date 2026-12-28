# When two scans share one wrong inspection

[Six-page paper](../../output/pdf/camera-reports.pdf) · [LaTeX bundle](../../output/camera-reports-arxiv.zip) · [Reproduce the experiment](../../docs/inspection.md) · [Data](../../results/inspection) · [Analysis plan](../../experiments/inspection-protocol.md)

The paper studies the information available to a controller when a simulated camera completes its exposure but reports an incorrect grade. The waiting bound assumes one short error and truthful age, identity and eligibility signals. The aligned counterexamples extend the original 7 ms example after the panel. The throughput results are conditional on the tested settings.

Run `make inspection-paper` in the repository root. This checks tables and figures against the evidence, packages the source and compiles the extracted files. To build separately, extract the two TeX files into an empty directory and run `pdflatex -no-shell-escape -halt-on-error main.tex` three times. No external assets, bibliography processor, network access or custom class are needed. The package is prepared for submission. It has not been submitted or peer reviewed.

## Reference checks

1. [Earlier simulated controller repairs at revision f44d6f3b](https://github.com/nazeeh111/CellProof/tree/f44d6f3b08610945cf84d7344fd9fd64c1a684e8/evidence)
2. [CODESYS documentation on the bus cycle and buffered inputs](https://content.helpme-codesys.com/en/CODESYS%20EtherCAT/_ecat_buscycle_task.html)
3. [Beckhoff on synchronous and asynchronous mapping](https://infosys.beckhoff.com/content/1033/ethercatsystem/2469110539.html)
4. [ECSS-Q-HB-60-02A, section 11.2.2, temporal redundancy at circuit level](https://ecss.nl/wp-content/uploads/2016/09/ECSS-Q-HB-60-02A1September2016.pdf#page=115)
5. [Sampath, Lafortune and Teneketzis, Active Diagnosis of Discrete-Event Systems, author copy](https://web.eecs.umich.edu/~teneket/pubs/ActiveDiagnosisOfDES-1998.pdf)
6. [Su, Zanella and Grastien, Diagnosability of Discrete-Event Systems with Uncertain Observations, IJCAI proceedings](https://ijcai.org/proceedings/2016/183)

The documentation and prior work establish background. The time bounds and numerical results use the specified synthetic model and the supplied traces.
