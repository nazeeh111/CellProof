"""Compile the packaged IEC tasks and independently test the actual executables."""

import json
import os
import subprocess

from cellproof.cases import KINDS, ROOT, Case
from cellproof.library import LIBRARY, example
from cellproof.runtime import Event, Row, Trace, digest, save
from checks.audit import EXPECTED, inspect
from checks.verify import require
from tools.controller_projects import BUNDLE, verified

BUILD = ROOT / "build/iec"
OUT = ROOT / "out/iec"


def fixture(job):
    def array(name, values):
        return "static const int " + name + "[] = {" + ",".join(map(str, values or [0])) + "};\n"

    faults = [v for f in job.faults for v in (KINDS.index(f.kind), f.at, f.span)]
    return (
        array("timing", job.params())
        + array("disturbances", faults)
        + f"static const int disturbance_count = {len(job.faults)};\n"
    )


def build(source, case, name, version, *, camera=None, restart=None):
    lib = ROOT / ".work/matiec/lib"
    work = BUILD / name / version
    work.mkdir(parents=True, exist_ok=True)
    (work / "project.st").write_bytes(source)
    setup = fixture(case)
    if restart is not None:
        cut, mode = restart
        require(
            camera is None
            and type(cut) is int
            and case.scan <= cut <= case.deadline
            and not cut % case.scan
            and type(mode) is int
            and 0 <= mode < 8,
            "Invalid restart fixture",
        )
        setup += f"#define REBOOT_SCAN {cut // case.scan}\n#define REBOOT_MODE {mode}\n"
    if camera is not None:
        ms, width = camera
        require(
            type(ms) is int and type(width) is int and ms >= 0 and 1 <= width <= case.deadline - ms,
            "Invalid simulated camera interval",
        )
        setup += f"#define CAMERA_SAMPLE_MS {ms}\n#define CAMERA_WIDTH_MS {width}\n"
    (work / "fixture.h").write_text(setup)
    subprocess.run(
        [ROOT / "build/matiec/iec2c", "-I", lib, "-T", ".", "project.st"],
        check=True,
        cwd=work,
        stdout=subprocess.PIPE,
    )
    require((work / "LOCATED_VARIABLES.h").read_bytes().strip() == b"", "External addresses forbidden")
    binary = work / "control" if version == "wrong-period" else OUT / name / version
    binary.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            os.getenv("CC", "cc"),
            "-std=gnu11",
            "-O1",
            "-I",
            lib / "C",
            "-I",
            ".",
            ROOT / "native/task.c",
            "SimCPU.c",
            "VirtualLine.c",
            "-lm",
            "-o",
            "run.tmp",
        ],
        check=True,
        cwd=work,
    )
    os.replace(work / "run.tmp", binary)
    return binary


def capture(program, job):
    raw = subprocess.check_output([program, "--trace"], text=True, timeout=20)
    lines = raw.splitlines()
    n = 1 + job.deadline // job.scan
    require(lines[0] == f"T,{job.scan * 1_000_000},{n}", "Incorrect task frequency or call count")
    rows, events = [], []
    for line in lines[1:]:
        tag, *rest = line.split(",")
        values = list(map(int, rest))
        if tag == "S":
            require(len(values) == 33 and not events, "Malformed scan")
            row = Row(*values[:10])
            row.x[:] = values[10:24]
            row.y[:] = values[24:]
            rows.append(row)
        else:
            require(tag == "E" and len(values) == 4, "Malformed event")
            events.append(Event(*values))
    require(len(rows) == n, "Truncated program output")
    return Trace(job, rows, events)


def verify():
    files = verified()
    report = dict(requirements=EXPECTED, bundle=digest(BUNDLE.read_bytes()), jobs={})
    for name in LIBRARY:
        case = Case.from_dict(json.loads(files[name + "/scenario.json"]))
        receipt = {}
        for version in ("original", "repaired"):
            source = files[f"{name}/{version}.st"]
            program = build(source, case, name, version)
            trace = capture(program, case)
            record = json.loads((example(name).folder / (version + ".json")).read_text())
            require(json.loads(json.dumps(trace.export())) == record, name + " task trace differs")
            verdict = inspect(trace)
            require(verdict["passed"] == (version == "repaired"), "Wrong scheduled outcome")
            last = trace.rows[-1]
            receipt[version] = dict(
                source=digest(source),
                trace=trace.fingerprint(),
                task_ms=case.scan,
                scans=len(trace.rows),
                counts=last.y[5:7],
                physical=[last.good, last.scrap],
                verdict=verdict,
            )
        report["jobs"][name] = receipt
        print(name, "scheduled traces match, original failed and repair passed", flush=True)
    # The simulation clock is fixed at 10 ms. A program compiled for 11 ms
    # must refuse this job, even if the scan values happen to look plausible.
    other = files["restart/original.st"].replace(b"T#10ms", b"T#11ms")
    period = Case.from_dict(json.loads(files["restart/scenario.json"]))
    result = subprocess.run(
        [build(other, period, "restart", "wrong-period")], capture_output=True, text=True, timeout=20
    )
    require(
        result.returncode == 3 and "Task interval differs" in result.stderr and not result.stdout,
        "Incorrect interval went undetected",
    )
    report["wrong_period_rejected"] = True
    save(OUT / "validation.json", report)
    print("11 ms control rejected before replay")
    return report


if __name__ == "__main__":
    verify()
