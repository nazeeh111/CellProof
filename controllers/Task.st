(* Offline fixture only. The process image belongs to the simulated cell.
   Scans counts the invocations of the configured program. *)
PROGRAM Commissioning
VAR
    Sorter : SortCell;
    Scans : DINT;
END_VAR
Sorter();
Scans := Scans + 1;
END_PROGRAM

CONFIGURATION VirtualLine
    RESOURCE SimCPU ON PLC
        TASK Periodic(INTERVAL := T#10ms, PRIORITY := 1);
        PROGRAM Station WITH Periodic : Commissioning;
    END_RESOURCE
END_CONFIGURATION
