"""Regenerate evidence under out/ and compare raw, uncompressed observations."""

import argparse
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from cellproof.cases import ROOT
from cellproof.runtime import digest
from checks.restart_record import check_all
from checks.verify import require

RESULTS = ROOT / "results/restarts"
EVIDENCE = ROOT / "evidence/restarts"


def same(a, b):
    def content(p):
        raw = p.read_bytes()
        return gzip.decompress(raw) if p.suffix == ".gz" else raw

    require(content(a) == content(b), "Different results: " + str(a))


def compare(folder, expected):
    def paths(root):
        return sorted(p.relative_to(root) for p in root.rglob("*") if p.is_file())

    require(paths(folder) == paths(expected), "Missing or extra data in " + str(folder))
    for rel in paths(expected):
        same(folder / rel, expected / rel)


def verify(focus):
    from cellproof.restart import run as search
    from checks.cross_line import run as other_line
    from checks.restart_limits import run as limits
    from checks.restart_panel import review
    from checks.restart_predict import run as predict
    from checks.restart_process import run as processes
    from experiments.restarts import run as experiment

    frozen = json.loads((RESULTS / "frozen.json").read_text())
    for filename, sha in frozen["files"].items():
        require(digest((ROOT / filename).read_bytes()) == sha, "Frozen input differs: " + filename)
    with TemporaryDirectory(prefix="cellproof-restart-") as tmp:
        base = Path(tmp)
        if focus in ("demo", "all"):
            search(base / "diagnoses")
            compare(base / "diagnoses", EVIDENCE / "diagnoses")
            checked = check_all(base / "diagnoses")
            require(
                checked == json.loads((EVIDENCE / "witnesses.json").read_text()), "Restart witness drift"
            )
            print("Recreated and checked all five minimal failures and edits.", flush=True)
        if focus in ("process", "all"):
            processes(base / "process")
            compare(base / "process", EVIDENCE / "process")
        if focus in ("experiments", "all"):
            src = base / "panel"
            experiment(src, frozen["seed"])
            for name in ("primary.jsonl.gz", "reserved.jsonl.gz", "inputs.json"):
                same(src / name, RESULTS / name)
            review(src, base / "review")
            for name in ("primary.csv.gz", "reserved.csv.gz", "summary.json"):
                same(base / "review" / name, RESULTS / name)
            for fn, files in [
                (limits, ["limits.json", "neighbors.csv"]),
                (predict, ["prediction.json", "blackout.csv"]),
                (other_line, ["line.json", "line.csv.gz"]),
            ]:
                folder = base / files[0].split(".")[0]
                fn(folder)
                for name in files:
                    same(folder / name, RESULTS / name)
            print("Reproduced native panels, boundary cases and independent line.", flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("focus", choices=["demo", "process", "experiments", "all"])
    verify(cli.parse_args().focus)
