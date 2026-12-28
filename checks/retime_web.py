"""Check all interactive outcomes against native independent verdicts."""

import csv
import json
import os
import subprocess

from cellproof.cases import ROOT
from checks.verify import require


def verify():
    with (ROOT / "results/retime/audit.csv").open() as f:
        entries = list(csv.DictReader(f))
    by_id = {(r["id"], r["target"], r["policy"]): r for r in entries}
    require(len(entries) == len(by_id) == 7560, "Missing rows")
    result = subprocess.run(
        [os.getenv("NODE", "node"), "checks/retime_web.mjs"],
        text=True,
        check=True,
        stdout=subprocess.PIPE,
        cwd=ROOT,
    )
    for line in result.stdout.splitlines():
        key = tuple(json.loads(line)[:3])
        actual = json.loads(line)[3:]
        row = by_id.pop(key)
        expected = [
            *(int(row[k]) if row[k] else None for k in ("observed_ms", "onset_ms", "edited_onset_ms")),
            *(
                row[k]
                for k in (
                    "baseline_failures",
                    "target_signature",
                    "original_failures",
                    "edited_failures",
                )
            ),
            int(row["supported"]),
            bool(int(row["unchanged_history"])) if row["project"] == "restart" else None,
        ]
        require(actual == expected, f"{key} browser {actual} native {expected}")
    require(not by_id, "Some WebAssembly outcomes missing")
    print(len(entries), "interactive timing comparisons match the independent native verdicts")


if __name__ == "__main__":
    verify()
