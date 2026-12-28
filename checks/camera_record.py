"""Independently check a Camera lab download using only bundled controller sources."""

import argparse
import json
from dataclasses import replace
from pathlib import Path

from cellproof.cases import ROOT, Case, Fault
from cellproof.runtime import canonical, digest, save, simulate
from checks.audit import EXPECTED, contract, inspect
from checks.inspection import DESIGNS, first, programs, replay, required, settings
from checks.receipts import reconcile
from checks.verify import require

BASE = ROOT / "results/inspection"


def background(line):
    require(type(line) is int and -2 <= line < 88, "Invalid line")
    if line < 0:
        return (
            Case(scan=5, bus=20, rx=0, tx=1, lot="R")
            if line == -1
            else Case(scan=7, bus=7, rx=0, tx=0, lot="R")
        )
    return settings(4 + line // 4, (line // 2) % 2, line % 2)


def verify(doc):
    require(contract()["oldest_valid_sample_ms"] == 42, "Review receiver limit")
    require(
        isinstance(doc, dict) and doc.get("format") == "cellproof.camera.v1",
        "Expected a Camera lab export",
    )
    design = doc["design"]
    require(design in DESIGNS, "Unknown controller")
    job = background(doc["line"])
    waits = dict(immediate=0, two=1, timed=required(job.scan), uniform=13)
    if doc["line"] == -2:
        waits["short"] = 7
    compiled = programs(
        BASE, json.loads((BASE / "manifest.json").read_text()), {(design, n) for n in waits.values()}
    )
    original = simulate(compiled[design, 0], job)
    at, _ = first(original)
    mode = doc["condition"]
    if mode in ("held", "drop"):
        job = replace(job, faults=(*job.faults, Fault("link", at + 8, 61)))
    if mode == "persistent":
        at = 0
    width = {"clean": 0, "pulse": 1, "burst": 8, "drop": 0, "held": 8, "persistent": job.deadline}[mode]
    reference = dict(
        format="cellproof.camera.v1",
        design=design,
        line=doc["line"],
        condition=mode,
        scenario=job.to_dict(),
        at=at,
        width=width,
        runs={},
    )
    result = dict(
        source=digest(canonical(doc)),
        requirements=EXPECTED,
        design=design,
        scenario=job.to_dict(),
        sample_start=at,
        width=width,
        programs={},
    )
    for name, wait in waits.items():
        commands = doc["runs"][name]["commands"]
        tr = replay(compiled[design, wait], job, at, width, commands, wait)
        check = inspect(tr)
        r = tr.rows[-1]
        reference["runs"][name] = dict(
            wait=wait,
            commands=commands,
            failures=",".join(sorted(check["failures"])),
            home=check["home_ms"],
            limit=check["limit_ms"],
            physical=[r.good, r.scrap],
            booked=r.y[5:7],
            picked=next((a.ms for a in tr.rows if a.y[2]), None),
            grip=next((a.ms for a in tr.events if a.code == 3), None),
            wrong=sum(a.code == 9 for a in tr.events),
        )
        result["programs"][name] = dict(
            scans=len(tr.rows),
            contract=check,
            actual_receipts=reconcile(tr),
            trace=tr.fingerprint(),
            source=digest((BASE / f"programs/{design}/wait-{wait:02d}.st").read_bytes()),
        )
    require(canonical(doc) == canonical(reference), "Incomplete or altered camera comparison")
    result["timed_passed"] = result["programs"]["timed"]["contract"]["passed"]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--require", choices=["immediate", "two", "uniform", "timed"])
    parser.add_argument(
        "--witness",
        choices=["immediate", "two", "uniform"],
        help="Extract the selected failing panel case and its controller-only diff",
    )
    parser.add_argument("--directory", type=Path, help="New directory for the reduced case")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    try:
        require(args.file.stat().st_size <= 250000, "Camera comparison too large")
        doc = json.loads(args.file.read_text())
        verified = verify(doc)
        if args.directory and not args.witness:
            raise ValueError("Choose a source rule with --witness")
        if args.witness:
            from checks.camera_minima import extract

            require(
                doc["line"] >= 0 and doc["condition"] != "persistent",
                "Choose a three-piece study line and a bounded condition",
            )
            require(
                not verified["programs"][args.witness]["contract"]["passed"]
                and verified["timed_passed"],
                "No supported diagnosis for that rule",
            )
            folder = args.directory or ROOT / "out" / (
                "witness-" + verified["source"][:12] + "-" + args.witness
            )
            uid = extract(doc["line"], doc["design"], doc["condition"], args.witness, folder)
            print("Verified reduced case", uid, "in", folder)
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        parser.error(str(exc))
    target = args.out or ROOT / "out" / ("camera-" + verified["source"][:12] + ".json")
    save(target, verified)
    for tag, r in verified["programs"].items():
        check = r["contract"]
        print(
            tag,
            "pass" if check["passed"] else "failed " + ", ".join(check["failures"]),
            "home",
            check["home_ms"],
            "ms",
        )
    print("Evidence", target)
    if args.require and not verified["programs"][args.require]["contract"]["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
