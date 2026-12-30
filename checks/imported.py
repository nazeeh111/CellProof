"""Independently rebuild the three frozen examples and challenge their edits."""

import argparse
import difflib
import gzip
import json
import os
import subprocess
from pathlib import Path

from cellproof.adapter import generate
from cellproof.runtime import ROOT, canonical, digest, save
from checks.dropin import evaluate, read
from checks.reserve import evaluate as challenge
from checks.state_transfer import audit as transfer_state
from checks.verify import require

FIXTURES = ROOT / "evidence/imported"
ARCHIVE = ROOT / "results/imported"
NAMES = ("ParcelStation", "SortLane", "Weiche")


def frozen():
    info = json.loads((ARCHIVE / "frozen.json").read_text())
    for path, sha in info["inputs"].items():
        require(
            path.startswith(("examples/independent/", "evidence/imported/")) and ".." not in path,
            "Invalid input name",
        )
        item = ROOT / path
        if item.is_relative_to(FIXTURES) and item.name in (
            "local.json",
            "record.json",
            "decisions.json",
        ):
            historical = ARCHIVE / "first-pass" / item.relative_to(FIXTURES)
            if historical.is_file():
                item = historical
        require(digest(item.read_bytes()) == sha, "Frozen data changed: " + path)
    return info


def rebuild(name):
    """Apply the exact, known content to a private copy, away from any checkout."""
    require(name in NAMES, "Unknown fixture")
    path = FIXTURES / name
    source = ROOT / "examples/independent" / (name + ".st")
    a = source.read_text()
    b = (path / "proposed.st").read_text()
    expected = "".join(
        difflib.unified_diff(
            a.splitlines(True), b.splitlines(True), "a/" + source.name, "b/" + source.name
        )
    )
    require(expected == (path / "controller.patch").read_text(), "Wrong diff")
    folder = ROOT / "build/import-check" / name
    folder.mkdir(exist_ok=True, parents=True)
    (folder / source.name).write_bytes(source.read_bytes())
    subprocess.run(
        ["git", "apply", str(path / "controller.patch")],
        cwd=folder,
        env=dict(os.environ, GIT_CEILING_DIRECTORIES=str(folder.parent)),
        check=True,
    )
    require((folder / source.name).read_bytes() == b.encode(), "Failed to apply diff")
    record = read(path / "record.json")
    binding = json.loads((path / "signals.json").read_text())
    require(record["mapping"] == binding, "Map changed")
    require(generate(a, binding)[0] == (path / "adapter.c").read_text(), "Different native adapter")
    return record, a, b


def main(name, seed, out, additional):
    doc, a, b = rebuild(name)
    local = json.loads((FIXTURES / name / "local.json").read_text())
    swaps = transfer_state(doc, a)
    require(
        swaps == json.loads((FIXTURES / name / "state.json").read_text()),
        "Private-state intervention differs",
    )
    save(out / (name + "-state.json"), swaps)
    verdict = evaluate(doc, a, b, wire=True)
    require(verdict["transfer"] == local["transfer"], "Timing transfer disagreement")
    require(
        verdict["accepted"] == local["accepted"]
        and verdict["passed"] == local["passed"]
        and len(verdict["tests"]) == local["total"]
        and verdict["same_motion_and_inputs"] == local["motion"]
        and verdict["changed_outputs"] == len(local["changed"])
        and verdict["first_change_ms"] == local["changed"][0],
        "Edited results disagree",
    )
    # Keep the original, published timing report comparable byte for byte.
    # Check the separate post-study panels before projecting that report.
    baseline = verdict.pop("orders")
    require(baseline["passed"] == baseline["total"] == 504, "Order sweep failed")
    grade_report = {"comparison": verdict.pop("grade_context"), "verification": verdict.pop("grades")}
    expected_grades = json.loads((FIXTURES / name / "grades.json").read_bytes())
    require(
        canonical(grade_report) == canonical(expected_grades), "Crossed grade and timing checks differ"
    )
    cross = verdict.pop("crossed")
    require(
        canonical(cross) == canonical(json.loads((FIXTURES / name / "crossed.json").read_bytes())),
        "Grade and return windows differ",
    )
    save(out / (name + "-crossed.json"), cross)
    window = verdict.pop("windows")
    expected_window = json.loads((FIXTURES / name / "windows.json").read_bytes())
    require(canonical(window) == canonical(expected_window), "Return placements differ")
    save(out / (name + "-windows.json"), window)
    save(out / (name + "-grades.json"), grade_report)
    save(out / (name + "-native.json"), verdict)
    print(
        name, verdict["wrong_credit"], verdict["passed"], "local checks reproduced natively", flush=True
    )
    if additional:
        panel = challenge(a, b, doc["mapping"], seed, out / (name + ".jsonl.gz"))
        save(out / (name + "-challenge.json"), panel)
        print(name, panel, flush=True)


def compare(out, additional):
    for name in NAMES:
        for suffix in (
            ["-native.json", "-challenge.json", ".jsonl.gz"] if additional else ["-native.json"]
        ):
            path = name + suffix
            if suffix.endswith(".gz"):
                require(
                    gzip.decompress((ARCHIVE / path).read_bytes())
                    == gzip.decompress((out / path).read_bytes()),
                    "Different raw comparison " + path,
                )
            else:
                require(
                    (ARCHIVE / path).read_bytes() == (out / path).read_bytes(), "Archive differs " + path
                )
        if additional:
            scores = json.loads((out / (name + "-challenge.json")).read_text())
            require(
                scores["raw"] == digest(gzip.decompress((out / (name + ".jsonl.gz")).read_bytes())),
                "Invalid result digest",
            )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=ROOT / "out/imported")
    cli.add_argument("--challenge", action="store_true")
    cli.add_argument("--compare", action="store_true")
    args = cli.parse_args()
    info = frozen()
    for name in NAMES:
        main(name, info["seed"], args.out, args.challenge)
    if args.compare:
        compare(args.out, args.challenge)
