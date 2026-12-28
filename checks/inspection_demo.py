"""Check a misclassified workpiece, the indistinguishable controls and real IEC tasks."""

import argparse
import difflib
import io
import json
from dataclasses import replace
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from cellproof.cases import ROOT, Case, Fault
from cellproof.library import example
from cellproof.runtime import digest, save
from checks.audit import EXPECTED, inspect
from checks.inspection import DESIGNS, PROGRAMS, programs, replay
from checks.release import applied
from checks.scheduled import build, capture
from checks.verify import original_tape, require

FILE = ROOT / "output/inspection-projects.zip"


def scenarios():
    base = Case(lot="R", scan=5, bus=20, rx=0, tx=1)
    for k, wait in zip(PROGRAMS, (0, 1, 13, 10), strict=True):
        yield k + "-other", replace(base, lot="G"), 280, 0, wait
        yield k + "-clean", base, 280, 0, wait
        yield k + "-pulse", base, 280, 1, wait
        yield k + "-persistent", base, 0, base.deadline, wait
    endpoint = Case((Fault("link", 288, 61),), lot="R", scan=7, bus=7, rx=0, tx=0)
    for n in (7, 8):
        yield f"edge-{n}-control", endpoint, 280, 0, n
        yield f"edge-{n}-burst", endpoint, 280, 8, n


def interface(trace):
    return b"".join(bytes(r.x) + bytes(r.y) for r in trace.rows)


def test_design(base, design, compiled):
    folder = base / "demo" / design
    diagnosis = json.loads((folder / "diagnosis.json").read_text())
    doc = json.loads((folder / "minimal.json").read_text())
    require(doc == diagnosis["witness"] and doc["design"] == design, "Wrong diagnosis")
    require(
        doc["width"] == 1 and doc["sample_start"] == 280 and doc["case"]["lot"] == "R",
        "Wrong minimal case",
    )
    files = base / "programs" / design
    old = example(design).proposed
    require(
        old.read_bytes() == (files / "wait-00.st").read_bytes()
        and digest(old.read_bytes()) == diagnosis["source"],
        "Receipt program changed",
    )
    require(
        (folder / "proposed.st").read_bytes() == (files / "wait-10.st").read_bytes(), "Unlisted edit"
    )
    require(
        (folder / "controller.patch").read_bytes() == (files / "wait-10.patch").read_bytes(),
        "Patch drift",
    )
    applied(
        old,
        (folder / "controller.patch").resolve(),
        folder / "proposed.st",
        old.relative_to(ROOT).as_posix(),
        "inspection-" + design,
    )
    saved = json.loads((folder / "trials.json").read_text())
    expected = list(scenarios())
    require(set(saved) == {row[0] for row in expected}, "Missing observation control")
    traces = {}
    evidence = {}
    for tag, job, at, width, wait in expected:
        item = saved[tag]
        require(
            Case.from_dict(item["case"]) == job
            and (item["start"], item["width"], item["wait"]) == (at, width, wait),
            "Mismatched case",
        )
        require(
            item["program"] == digest((files / f"wait-{wait:02d}.st").read_bytes()),
            "Bad source identity",
        )
        tr = replay(compiled[design, wait], job, at, width, item["commands"], wait)
        require(
            tr.fingerprint() == item["trace"] and digest(interface(tr)) == item["observation"],
            "Wrong replay",
        )
        traces[tag] = tr
        check = inspect(tr)
        grip = next(e for e in tr.events if e.code == 3)
        first = next(r for r in tr.rows if r.y[2])
        evidence[tag] = dict(
            contract=check,
            observation=item["observation"],
            grip_ms=grip.ms,
            first_pick_ms=first.ms,
            sample_ms=first.ms - first.age,
            physical=[tr.rows[-1].good, tr.rows[-1].scrap],
            plc=tr.rows[-1].y[5:7],
        )
        failure = tag.endswith("persistent") or tag in ("immediate-pulse", "two-pulse", "edge-7-burst")
        require(check["passed"] != failure, "Unexpected result on " + tag)
        if failure:
            require(any(e.code == 9 for e in tr.events), "Missing incorrect route")
    for name, tag in [
        ("healthy", "immediate-other"),
        ("original", "immediate-pulse"),
        ("repaired", "timed-pulse"),
    ]:
        record = json.loads((folder / (name + ".json")).read_text())
        require(record == json.loads(json.dumps(traces[tag].export())), "Full trace differs")
    old_run = traces["immediate-pulse"]
    require(old_run.case == Case.from_dict(doc["case"]), "Different witness")
    require(
        evidence["immediate-pulse"]["first_pick_ms"] == diagnosis["requested_ms"]
        and evidence["immediate-pulse"]["contract"]["deposits"] == [diagnosis["deposit_ms"]],
        "Bad chronology",
    )
    for rule in PROGRAMS:
        healthy = interface(traces[rule + "-other"])
        require(
            interface(traces[rule + "-persistent"]) == healthy, "Persistent truth leaked to the block"
        )
        require(
            (interface(traces[rule + "-pulse"]) == healthy) == (rule in ("immediate", "two")),
            "Unexpected observability",
        )
    before = traces["edge-7-burst"].rows[47]
    require(
        before.ms == 329 and before.age == 42 and before.y[2] and not before.x[6],
        "Missing inclusive age endpoint",
    )
    clean, corrupt = traces["timed-other"], traces["timed-pulse"]
    separating = next(a.ms for a, b in zip(clean.rows, corrupt.rows, strict=True) if a.x[:] != b.x[:])
    require(separating == 300 and evidence["timed-pulse"]["grip_ms"] == 351, "No new separating sample")
    frozen = [r.record() for r in old_run.rows]
    baseline = original_tape(compiled[design, 0], frozen)
    opposed = original_tape(compiled[design, 10], frozen)
    require(baseline == [r.y[:] for r in old_run.rows], "Original tape failure")
    active = diagnosis["requested_ms"] // old_run.case.scan
    require(baseline[active][2] == 1 and not opposed[active][2], "Same request on original tape")
    return dict(
        scans=len(frozen),
        changed_outputs=sum(x != y for x, y in zip(baseline, opposed, strict=True)),
        first_new_input_ms=separating,
        trials=evidence,
    )


def project_files(base):
    data = {"LICENSE": (ROOT / "LICENSE").read_bytes()}
    task = (ROOT / "controllers/Task.st").read_text().replace("T#10ms", "T#5ms")
    for d in DESIGNS:
        folder = base / "demo" / d
        versions = {}
        for n, k in [(0, "original"), (1, "two-scans"), (10, "repaired")]:
            src = (base / f"programs/{d}/wait-{n:02d}.st").read_text()
            versions[k] = src.rstrip() + "\n\n" + task
            data[d + "/" + k + ".st"] = versions[k].encode()
        data[d + "/change.patch"] = "".join(
            difflib.unified_diff(
                versions["original"].splitlines(True),
                versions["repaired"].splitlines(True),
                "a/original.st",
                "b/original.st",
            )
        ).encode()
        data[d + "/scenario.json"] = (folder / "minimal.json").read_bytes()
    data["README.md"] = (ROOT / "controllers/inspection.md").read_bytes()
    return data


def package(base, path):
    payload = io.BytesIO()
    with ZipFile(payload, "w") as z:
        for name, data in project_files(base).items():
            z.writestr(ZipInfo(name, (2026, 12, 28, 0, 0, 0)), data, compress_type=ZIP_DEFLATED)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload.getvalue())


def scheduled(base, path):
    expected = project_files(base)
    with ZipFile(path) as z:
        require(
            z.namelist() == list(expected) and all(z.read(k) == v for k, v in expected.items()),
            "Unexpected task payload",
        )
        files = {name: z.read(name) for name in z.namelist()}
    results = {}
    for name in DESIGNS:
        doc = json.loads(files[name + "/scenario.json"])
        job = Case.from_dict(doc["case"])
        require(job.scan == 5 and job.lot == "R", "Wrong configured job")
        recordings = json.loads((base / "demo" / name / "trials.json").read_text())
        root = ROOT / "build/inspection-config" / name
        root.mkdir(parents=True, exist_ok=True)
        for f in ("original.st", "repaired.st", "change.patch"):
            (root / f).write_bytes(files[name + "/" + f])
        applied(
            root / "original.st",
            root / "change.patch",
            root / "repaired.st",
            "original.st",
            "camera-task-" + name,
        )
        for stage, tag in (("original", "immediate"), ("two-scans", "two"), ("repaired", "timed")):
            st = files[name + "/" + stage + ".st"]
            process = build(
                st, job, "inspection-" + name, stage, camera=(doc["sample_start"], doc["width"])
            )
            tr = capture(process, job)
            require(tr.fingerprint() == recordings[tag + "-pulse"]["trace"], "Wrong scheduled execution")
            verdict = inspect(tr)
            require(verdict["passed"] == (stage == "repaired"), "Unexpected scheduled verdict")
            results[name + "/" + stage] = dict(task=digest(st), trace=tr.fingerprint(), status=verdict)
            print(name, stage, len(tr.rows), "scheduled scans", verdict["passed"], flush=True)
    return results


def validate(base, path):
    manifest = json.loads((base / "manifest.json").read_text())
    compiled = programs(base, manifest, {(d, n) for d in DESIGNS for *_, n in scenarios()})
    result = dict(requirements=EXPECTED, programs={})
    for d in DESIGNS:
        result["programs"][d] = test_design(base, d, compiled)
        print(d, "20 reconstructed cases, persistent ambiguity confirmed", flush=True)
    result["tasks"] = scheduled(base, path)
    result["bundle"] = digest(path.read_bytes())
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "out/inspection")
    parser.add_argument("--out", type=Path, default=ROOT / "out/inspection/demo/verification.json")
    parser.add_argument(
        "--package", type=Path, help="Generate and check a new standalone project bundle"
    )
    args = parser.parse_args()
    if args.package:
        package(args.source, args.package)
    save(args.out, validate(args.source, args.package or FILE))
