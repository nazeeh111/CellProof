# Controller reinitialization experiments

This source bundle contains ten simulated periodic task configurations. Each file contains an independent SortCell function block, its calling program and the task declaration. No I/O address is assigned. Run the fixtures using `make restart-projects` in the matching source checkout. The bundled JSON specifies the work order, cut time in milliseconds and simulated persistence profile of each task. The native fixture uses `native/task.c` and checks one generated invocation per scan. The auxiliary scheduler count restarts at zero, while the field clock continues.

- `restart-receipt` uses a 10 ms task and two rejects. Pause for 1 ms and reset the task at 1,240 ms.
- `restart-link` uses a 22 ms task. A temporary communication outage leaves a stale image on the restart at 660 ms.

The volatile program loses the ledger. The two split profiles restore current counts with the previous ticket, or the current ticket with the previous counts. The three complete marker profiles restore the previous booking with no receipt input, the ID alone, or the ID and tray. The late and truncated profiles use the same tray source with a one-scan-old marker or only its low three bits. Some configured programs are intended to fail. A successful executable exit confirms that the scheduler ran. Read the rule verdict from the independent checker.

The marker is declared as a DINT. Only that field is restored in the coded profiles. The harness explicitly implements the storage model. The RETAIN qualifier alone does not guarantee these semantics on any device. A job starts with a zero marker. These sources assume a stable receiver, at most one outstanding receipt, no skipped scan, no unrelated memory loss and at most six pieces. No physical controller is targeted.
