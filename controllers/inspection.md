# Inspecting a delayed camera report

These offline IEC 61131-3 projects run two different sorting programs on a 5 ms task. Each starts from a version whose original receipt error is already corrected. In the supplied scenario a single reject is incorrectly reported as good in the image sampled at 280 ms. The input is sampled every 20 ms. Repeated scans can therefore use the same sample.

Each directory has a complete original task, a two-scan check, a task waiting at least 50 ms and a patch from the original to the timed version. The 5 ms period is part of the correction. Do not use the task with a different period. The assumed disturbance is one interval up to 8 ms with a maximum accepted image age of 42 ms. A persistent incorrect verdict still misroutes the piece. No physical I/O is assigned.

In the matching repository run `make inspection-demo` to validate this archive, compile the configurations and check every output and event against the independently reconstructed traces. Then run the executables under `out/iec/inspection-restart/` and `out/iec/inspection-edge/`. Each folder has `original`, `two-scans` and `repaired`. Use `--trace` to print the entire observation history.

The simulator applies the interval to the reported verdict at the sample timestamp. Its work order stays fixed. It does not represent a machine safety function or a deployment tool.
