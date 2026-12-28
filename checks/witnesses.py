"""Independently verify the archived reductions and extract a selected repair.

Minimality refers to the original discovery signature, so this check imports
that monitor. The commissioning verdict still comes from checks.verify.
"""

import argparse
import csv
import json
from dataclasses import replace
from functools import lru_cache
from pathlib import Path

from cellproof.cases import ROOT, Case, Fault
from cellproof.library import PROJECTS, example
from cellproof.runtime import canonical, compile_st, digest, save, simulate
from cellproof.screen import screen
from checks.audit import EXPECTED, contract, inspect
from checks.challenges import paired
from checks.verify import require, validate
from experiments.report import read

BASE = ROOT / "results/raw"


def profile(seed):
    data = read(BASE, f"discovery/{seed}.json")
    decisions = json.loads(read(BASE, f"audit/{seed}.json"))
    doc = json.loads(data)
    require(
        seed == doc["id"] == decisions["id"]
        and digest(data) == decisions["discovery_sha256"]
        and decisions["requirements"] == EXPECTED,
        "Unmatched discovery and audit",
    )
    ref = Case.from_dict(doc["reference"])
    found = set()
    for trial, decision in zip(doc["trials"], decisions["trials"], strict=True):
        names = ("project", "method", "view")
        key = tuple(trial[k] for k in names)
        require(
            key not in found
            and trial["profile"] == seed
            and all(decision[k] == trial[k] for k in names),
            "Incorrect campaign pairing",
        )
        found.add(key)
        if not decision["accepted"]:
            continue
        proof = trial["proposal"]
        index = proof["index"]
        if index == 0:
            case = ref
            code = trial["calibration_target"]
            require(code and code == trial["calibration_discovery"], "Nominal event differs")
        else:
            selected = trial["tests"][index - 1]
            case = replace(ref, faults=(Fault(selected["kind"], selected["at"], selected["span"]),))
            code = selected["target"]
            require(code and code == selected["discovery"], "Selected event differs")
        require(
            decisions["candidates"][proof["candidate"]]["ok"] and decision["replay"]["ok"],
            "Unqualified source",
        )
        yield key, case, Case.from_dict(proof["minimal"]), code, proof


def smaller(job):
    """One legal reduction in this experiment's single-disturbance design."""
    require(len(job.faults) <= 1, "Expected zero or one disturbance")
    if job.faults:
        (f,) = job.faults
        yield replace(job, faults=())
        if f.span > 1:
            for dt in (0, 1):
                yield replace(job, faults=(Fault(f.kind, f.at + dt, f.span - 1),))
    if len(job.lot) > 1:
        shorter = job.lot[:-1]
        if all(f.at + f.span <= 1500 * len(shorter) + 450 for f in job.faults):
            yield replace(job, lot=shorter)


def compatible(original, mini):
    require(
        original.lot.startswith(mini.lot)
        and replace(original, lot=mini.lot, faults=mini.faults) == mini,
        "Reduction changed clocks or lot",
    )
    if mini.faults:
        require(len(mini.faults) == len(original.faults) == 1, "Changed number of intervals")
        a, b = original.faults[0], mini.faults[0]
        require(
            a.kind == b.kind and a.at <= b.at and b.at + b.span <= a.at + a.span, "Moved disturbance"
        )


def verify_minimum(name, mini, code):
    entry = example(name)
    original = compile_st(entry.source.read_text())
    run = simulate(original, mini)
    reason = screen(run)
    require(reason and reason.code == code and not inspect(run)["passed"], "Reduced failure changed")
    edited = simulate(compile_st(entry.proposed.read_text()), mini)
    require(inspect(edited)["passed"], "Edit failed the reduced job")
    attempts = 0
    for job in smaller(mini):
        other = screen(simulate(original, job))
        require(not other or other.code != code, "Further elementary reduction exists")
        attempts += 1
    return attempts


def check_all():
    contract()
    info = json.loads(read(BASE, "environment.json"))
    observed = {}
    saved = {}
    with (ROOT / "results/campaigns.csv").open() as f:
        expected = {
            (int(t["profile"]), t["project"], t["method"], t["view"]): int(t["capped"])
            for t in csv.DictReader(f)
            if t["accepted"] == "1"
        }
    for seed in info["seeds"]:
        for (name, method, view), case, mini, code, proof in profile(seed):
            require(
                expected.pop((seed, name, method, view)) == proof["index"], "Published index differs"
            )
            compatible(case, mini)
            key = (name, mini, code)
            if key not in saved:
                saved[key] = verify_minimum(name, mini, code)
            entry = example(name)
            require(candidate(proof["candidate"]) == entry.proposed.read_bytes(), "Patch drift")
            row = observed.setdefault(name, dict(campaigns=0, minima=0, neighbors=0))
            row["campaigns"] += 1
        print(seed, len(saved), "distinct reductions checked", flush=True)
    require(not expected, "Missing accepted campaigns")
    for (name, _, _), count in saved.items():
        observed[name]["minima"] += 1
        observed[name]["neighbors"] += count
    return dict(
        requirements=EXPECTED,
        campaigns=sum(t["campaigns"] for t in observed.values()),
        distinct=len(saved),
        neighbors=sum(saved.values()),
        projects=observed,
    )


@lru_cache(None)
def candidate(key):
    require(len(key) == 64 and all(c in "0123456789abcdef" for c in key), "Invalid candidate key")
    src = read(BASE, "proposals/" + key + ".st")
    require(digest(src) == key, "Edited ST differs")
    return src


def extract(seed, name, method, view, folder, wire=False):
    # No new search, selection, shrinking or refitting.
    from cellproof.repair import alternatives, explanation, patch

    contract()
    info = json.loads(read(BASE, "environment.json"))
    require(
        seed in info["seeds"]
        and name in PROJECTS
        and method in info["methods"]
        and view in info["views"],
        "Unknown campaign",
    )
    job = next((t for t in profile(seed) if t[0] == (name, method, view)), None)
    require(job is not None, "No accepted proposal in this campaign")
    _, case, mini, code, proof = job
    compatible(case, mini)
    neighbors = verify_minimum(name, mini, code)
    entry = example(name)
    source = entry.source.read_text()
    edit = candidate(proof["candidate"]).decode()
    require(edit == entry.proposed.read_text(), "Different target source")
    old = compile_st(source)
    before = simulate(old, case)
    after = simulate(compile_st(edit), case)
    finding = screen(before)
    require(
        before.fingerprint() == proof["entry_digest"] and finding and finding.code == code,
        "Selected trace differs",
    )
    relative = entry.source.relative_to(ROOT).as_posix()
    change = patch(source, edit, relative)
    require(change == entry.patch.read_text(), "Published patch differs")
    target = folder / name
    require(not folder.exists() or not any(folder.iterdir()), "Choose a new destination")
    target.mkdir(parents=True, exist_ok=True)
    (target / "controller.patch").write_text(change)
    (target / "proposed.st").write_text(edit)
    save(target / "original.json", before.export(), compact=True)
    save(target / "repaired.json", after.export(), compact=True)
    save(target / "minimal.json", mini.to_dict())
    save(
        folder / "studio.json",
        dict(project=name, scenario=case.to_dict(), original=before.export(), proposed=after.export()),
        compact=True,
    )
    save(
        target / "diagnosis.json",
        dict(
            project=name,
            profile=seed,
            method=method,
            view=view,
            index=proof["index"],
            source=relative,
            original_sha256=digest(source),
            proposed_sha256=digest(edit),
            patch_sha256=digest(change),
            original_trace=before.fingerprint(),
            repaired_trace=after.fingerprint(),
            case=case.to_dict(),
            minimized=mini.to_dict(),
            failure=finding.to_dict(),
            explanation=explanation(before, finding),
            hypotheses=alternatives(old, case, before),
            elementary_reductions_checked=neighbors,
            attempts=proof["edits"],
        ),
    )
    # Use the original reserved suite and require it to match the archived definitions.
    tests = list(paired(730000 + seed))
    reserved = json.loads(read(BASE, f"audit/{seed}.json"))["reserved"]
    require(
        canonical({k: c.to_dict() for k, c in tests}) == canonical(reserved), "Reserved jobs changed"
    )
    audit = validate(target, tests, wire, folder)
    save(folder / "verification.json", audit)
    return audit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("audit")
    cli = sub.add_parser("extract")
    cli.add_argument("profile", type=int)
    cli.add_argument("project", choices=PROJECTS)
    cli.add_argument("method")
    cli.add_argument("view")
    cli.add_argument("--out", type=Path)
    cli.add_argument("--wire", action="store_true")
    args = parser.parse_args()
    if args.cmd == "audit":
        result = check_all()
        save(ROOT / "out/minima.json", result)
        print(result)
        return
    try:
        root = args.out or ROOT / "out" / f"{args.profile}-{args.project}-{args.method}-{args.view}"
        report = extract(args.profile, args.project, args.method, args.view, root, args.wire)
    except ValueError as err:
        parser.error(str(err))
    print(root, report["recorded_inputs"], "scans,", report["passed"], "reserved runs passed")


if __name__ == "__main__":
    main()
