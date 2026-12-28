"""Reconstruct the camera panel with a second count ledger for diagnostics."""

import argparse
import csv
import gzip
import json
from collections import Counter
from pathlib import Path

from cellproof.cases import ROOT, Case
from cellproof.runtime import digest, save
from checks.audit import EXPECTED, inspect
from checks.inspection import programs, replay
from checks.receipts import reconcile
from checks.verify import require


def audit(base):
    manifest = json.loads((base / "manifest.json").read_text())
    blocks = programs(base, manifest)
    with (base / "audit.csv").open() as stream:
        rows = {
            (int(r["period"]), int(r["load"]), int(r["law"]), r["design"], r["condition"], r["rule"]): r
            for r in csv.DictReader(stream)
        }
    require(len(rows) == 3520, "Incomplete camera panel")
    totals = Counter()
    affected = Counter()
    for p in range(4, 26):
        payload = gzip.decompress((base / f"raw/{p:02d}.json.gz").read_bytes())
        require(digest(payload) == manifest["observations"][str(p)], "Changed command tape")
        for group in json.loads(payload):
            design = group["design"]
            for name, case in group["trials"].items():
                job = Case.from_dict(case["case"])
                for rule, data in case["programs"].items():
                    row = rows.pop((p, group["load"], group["law"], design, name, rule))
                    n = data["waits"]
                    tr = replay(
                        blocks[design, n], job, group["sample"], case["width"], data["commands"], n
                    )
                    require(
                        digest(bytes(tr.rows)) == row["rows_sha256"]
                        and digest(bytes(tr.events)) == row["events_sha256"],
                        "Execution differs",
                    )
                    actual = reconcile(tr)
                    decision = inspect(tr)
                    require(
                        sorted(decision["failures"]) == sorted(filter(None, row["failed"].split(","))),
                        "Requirement drift",
                    )
                    require(len(actual["misrouted"]) == int(row["wrong"]), "Route mismatch")
                    require(actual["deposits"] == 3, "Unfinished test")
                    totals.update(
                        jobs=1,
                        scans=actual["scans"],
                        deposits=actual["deposits"],
                        ledger_discrepancies=int(bool(actual["first_mismatch"])),
                    )
                    if actual["misrouted"]:
                        require(not decision["passed"], "A wrong route was accepted")
                        affected.update(
                            jobs=1,
                            scans=actual["scans"],
                            deposits=actual["deposits"],
                            ledger_discrepancies=int(bool(actual["first_mismatch"])),
                        )
                        affected.update(decision["failures"].keys())
        print("Checked physical receipts through", p, "ms", flush=True)
    require(not rows, "Not all panel jobs were observed")
    return dict(requirements=EXPECTED, all_jobs=dict(totals), wrong_route_jobs=dict(affected))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source", type=Path, default=ROOT / "results/inspection")
    cli.add_argument("--out", type=Path, default=ROOT / "out/camera-ledger.json")
    args = cli.parse_args()
    report = audit(args.source)
    save(args.out, report)
    print(report)
