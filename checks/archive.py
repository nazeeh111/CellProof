"""Compare archived experiment records by their uncompressed contents."""

import argparse
import gzip
from pathlib import Path

from cellproof.cases import ROOT
from checks.verify import require


def data(path):
    blob = path.read_bytes()
    return gzip.decompress(blob) if path.suffix == ".gz" else blob


def compare(name, base, exhaustive=False):
    expected = ROOT / "results" / name
    checked = 0
    for path in sorted(expected.rglob("*")):
        if not path.is_file() or (path.name == "verified.json" and not exhaustive):
            continue
        key = path.relative_to(expected)
        target = base / key
        require(target.is_file() and data(path) == data(target), f"Changed or missing result: {key}")
        checked += 1
    require(checked > 0, "No files checked")
    return checked


if __name__ == "__main__":
    cmd = argparse.ArgumentParser(description=__doc__)
    cmd.add_argument("study", choices=["retime", "pulses", "inspection", "motion"])
    cmd.add_argument("base", type=Path)
    cmd.add_argument("--exhaustive", action="store_true")
    args = cmd.parse_args()
    print(compare(args.study, args.base, args.exhaustive), "uncompressed records matched")
