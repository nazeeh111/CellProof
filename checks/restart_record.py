"""Verify exported restart comparisons and reviewable proposals without running supplied code."""

import argparse
import difflib
import json
import os
import subprocess
from dataclasses import replace
from pathlib import Path

from cellproof.cases import ROOT, Case
from cellproof.runtime import canonical, compile_st, digest, save, simulate
from checks.audit import EXPECTED, inspect
from checks.receipts import reconcile
from checks.restart_panel import INTACT, MODES, ORIGINAL, check_program, drive, file_for
from checks.verify import require


def validate(doc):
    require(
        type(doc) is dict
        and set(doc) == {"format", "case", "restart", "modes"}
        and doc["format"] == "cellproof.restart.v1",
        "Not a restart comparison",
    )
    job = Case.from_dict(doc["case"])
    require(canonical(doc["case"]) == canonical(job.to_dict()), "Incomplete job")
    cut = doc["restart"]
    require(
        cut == "every" or type(cut) is int and 0 < cut <= job.deadline and cut % job.scan == 0,
        "Invalid restart time",
    )
    position = -1 if cut == "every" else cut // job.scan
    require(set(doc["modes"]) == set(MODES), "Every program is required")
    baseline = simulate(compile_st(ORIGINAL.read_text()), job)
    before = inspect(baseline)
    result = dict(requirements=EXPECTED, record=digest(canonical(doc)), control=before, verdicts={})
    histories = {}
    for name in MODES:
        d = doc["modes"][name]
        require(type(d) is dict and set(d) == {"commands", "markers"}, "Unexpected fields")
        tr = drive(job, d["commands"])
        check_program(tr, name, position, d["markers"])
        histories[name] = tr
        outcome = inspect(tr)
        ledger = reconcile(tr)
        identical = bytes(tr.rows) == bytes(baseline.rows) and bytes(tr.events) == bytes(baseline.events)
        if name in INTACT:
            require(identical and outcome == before, "Candidate changed the original scan history")
        result["verdicts"][name] = dict(
            **outcome, ledger=ledger, same_as_control=identical, history=tr.fingerprint()
        )
    return result, histories


def expected_storage(name):
    if name in ("volatile", "totals_first", "ticket_first"):
        return dict(
            survives={
                "volatile": "nothing",
                "totals_first": "new totals and previous ID",
                "ticket_first": "new ID and previous totals",
            }[name]
        )
    return dict(
        survives="Marker",
        bits={"blind": 5, "truncated": 3}.get(name, 4),
        delay_scans=int(name == "late"),
    )


def apply(folder, mode, codec):
    root = ROOT / "build/restart-patch" / mode
    root.mkdir(parents=True, exist_ok=True)
    for filename in ("original.st", "storage.json"):
        (root / filename).write_bytes((folder / filename).read_bytes())
    patch = (folder / "change.patch").resolve()
    for name, st, profile in [
        (mode, "original.st", "storage.json"),
        (codec, "proposed.st", "proposed-storage.json"),
    ]:
        require((folder / st).read_bytes() == file_for(name).read_bytes(), "Modified source")
        require(
            json.loads((folder / profile).read_text()) == expected_storage(name),
            "Modified storage profile",
        )
    # Reject the entire patch before invoking git unless it matches the two
    # exact edits built here from trusted files and fixed storage policies.
    expected = ""
    for path, left, right in [
        ("original.st", file_for(mode).read_text(), file_for(codec).read_text()),
        (
            "storage.json",
            *(json.dumps(expected_storage(m), sort_keys=True, indent=2) + "\n" for m in (mode, codec)),
        ),
    ]:
        expected += "".join(
            difflib.unified_diff(left.splitlines(True), right.splitlines(True), "a/" + path, "b/" + path)
        )
    require(patch.read_bytes() == expected.encode(), "Different controller or storage patch")
    env = dict(os.environ, GIT_CEILING_DIRECTORIES=str(root.parent))
    for flags in (["--check"], []):
        subprocess.run(["git", "apply", *flags, patch], check=True, cwd=root, env=env)
    require(
        (root / "original.st").read_bytes() == (folder / "proposed.st").read_bytes()
        and (root / "storage.json").read_bytes() == (folder / "proposed-storage.json").read_bytes(),
        "Patch does not reproduce edit",
    )


def classify(trace):
    end = trace.rows[-1]
    target = trace.case.lot
    total = end.y[5] + end.y[6]
    if total != len(target):
        return "loss" if total < len(target) else "excess"
    if end.y[5] != target.count("G"):
        return "grade"
    if not inspect(trace)["passed"]:
        return "transient"
    return None


def smaller(job, at):
    # A single reset and at most one one-ms disturbance in this archive.
    require(len(job.faults) <= 1 and all(f.span == 1 for f in job.faults), "Unexpected reduction family")
    if job.faults:
        yield replace(job, faults=()), at
    if len(job.lot) > 1 and at <= 1500 * (len(job.lot) - 1) + 450:
        yield replace(job, lot=job.lot[:-1]), at
    for t in range(job.scan, at, job.scan):
        yield job, t


def reset_run(job, mode, cut):
    """For local minimality, run the trusted controller in closed loop."""
    from cellproof.reboot import replay

    return replay(job, mode, [cut])[0]


def check_diagnosis(folder):
    mode = folder.name
    note = json.loads((folder / "review.json").read_text())
    codec = note["restore"]
    require(
        mode == note["fault"] and mode in MODES and mode not in INTACT and codec in INTACT,
        "Invalid diagnosis",
    )
    apply(folder, mode, codec)
    doc = json.loads((folder / "minimal.json").read_text())
    audit, traces = validate(doc)
    a, b = traces[mode], traces[codec]
    cut = doc["restart"]
    require(cut == note["cut_ms"] and type(cut) is int, "Wrong witness time")
    require(
        audit["control"]["passed"] and not inspect(a)["passed"] and inspect(b)["passed"],
        "Missing failure or repair",
    )
    require(
        note["source"] == digest(file_for(mode).read_bytes())
        and note["edit"] == digest(file_for(codec).read_bytes())
        and note["patch"] == digest((folder / "change.patch").read_bytes()),
        "Patch manifest changed",
    )
    for key, tr, archive in (("incident", a, "original"), ("comparison", b, "proposed")):
        require(
            tr.fingerprint() == note[key]
            and json.loads((folder / (archive + ".json")).read_text())
            == json.loads(canonical(tr.export())),
            "Different trace",
        )
    require(
        bytes(a.events) == bytes(b.events)
        and all(
            x.record()[:29] == y.record()[:29] and x.y[8] == y.y[8]
            for x, y in zip(a.rows, b.rows, strict=True)
        ),
        "Physical or input trace changed",
    )
    changes = [x.ms for x, y in zip(a.rows, b.rows, strict=True) if x.y[:] != y.y[:]]
    require(changes and changes[0] == cut, "Unexpected first change")
    goal = classify(a)
    require(goal == note["symptom"], "Mismatched signature")
    require(
        note["alternatives"]
        == [
            dict(policy=case, signature=classify(run), final=run.rows[-1].y[5:8])
            for case, run in traces.items()
        ],
        "Incorrect competing explanations",
    )
    count = 0
    for job, t in smaller(a.case, cut):
        require(classify(reset_run(job, mode, t)) != goal, "A simpler witness exists")
        count += 1
    return dict(
        original=inspect(a),
        repair=inspect(b),
        signature=goal,
        first_change_ms=cut,
        recorded_inputs=len(a.rows),
        changed_scans=len(changes),
        earlier_or_smaller=count,
        trace=a.fingerprint(),
        edited=b.fingerprint(),
        controller_changed=file_for(mode) != file_for(codec),
    )


def check_all(folder):
    reports = {}
    for mode in MODES:
        if mode not in INTACT:
            reports[mode] = check_diagnosis(folder / mode)
            print(
                mode,
                reports[mode]["signature"],
                reports[mode]["changed_scans"],
                "changed scans",
                flush=True,
            )
    return dict(requirements=EXPECTED, diagnoses=reports)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path, nargs="?")
    parser.add_argument("--diagnoses", type=Path)
    parser.add_argument("--require", choices=MODES)
    parser.add_argument("--out", type=Path, default=ROOT / "out/restart-record.json")
    args = parser.parse_args()
    if args.diagnoses and not args.record and not args.require:
        save(args.out, check_all(args.diagnoses))
    elif args.record and not args.diagnoses:
        require(args.record.stat().st_size < 4_000_000, "Oversized record")
        result, _ = validate(json.loads(args.record.read_text()))
        save(args.out, result)
        for name, item in result["verdicts"].items():
            print(name, "pass" if item["passed"] else "failed " + ",".join(item["failures"]))
        if args.require and not result["verdicts"][args.require]["passed"]:
            raise SystemExit(1)
    else:
        parser.error("Provide one studio export or --diagnoses FOLDER")
