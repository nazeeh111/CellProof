"""Check a full MATIEC scheduler across a simulated task reinitialization."""

import argparse
import io
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from cellproof.cases import ROOT, Case, Fault
from cellproof.reboot import replay
from cellproof.runtime import digest, save
from checks.audit import EXPECTED, inspect
from checks.restart_panel import INTACT, MODES, file_for
from checks.scheduled import build, capture
from checks.verify import require

BUNDLE = ROOT / "output/restart-projects.zip"


def fixtures():
    panel = json.loads((ROOT / "examples/restart-blackout.json").read_text())
    return [
        ("restart-receipt", Case((Fault("pause", 1240, 1),), lot="RR"), 1240, MODES),
        ("restart-link", Case.from_dict(panel["case"]), panel["restart"], ("late", "tray")),
    ]


def contents():
    files = {
        "README.md": (ROOT / "controllers/restart/README.md").read_bytes(),
        "LICENSE": (ROOT / "LICENSE").read_bytes(),
    }
    for label, case, cut, names in fixtures():
        task = (ROOT / "controllers/Task.st").read_text().replace("T#10ms", f"T#{case.scan}ms")
        spec = dict(job=case.to_dict(), reset_ms=cut, models={name: MODES.index(name) for name in names})
        files[label + "/fixture.json"] = (json.dumps(spec, indent=2, sort_keys=True) + "\n").encode()
        for name in names:
            files[f"{label}/{name}.st"] = (file_for(name).read_text().rstrip() + "\n\n" + task).encode()
    return files


def package():
    blob = io.BytesIO()
    with ZipFile(blob, "w") as z:
        for name, data in contents().items():
            z.writestr(ZipInfo(name, (2026, 12, 29, 0, 0, 0)), data, compress_type=ZIP_DEFLATED)
    return blob.getvalue()


def verify(out):
    expected = contents()
    with ZipFile(BUNDLE) as z:
        require(
            z.namelist() == list(expected) and all(z.read(k) == v for k, v in expected.items()),
            "Bad restart bundle",
        )
        record = dict(requirements=EXPECTED, bundle=digest(BUNDLE.read_bytes()), tasks={})
        for label, job, cut, names in fixtures():
            for mode in names:
                name = f"{label}/{mode}"
                st = z.read(name + ".st")
                binary = build(st, job, label, mode, restart=(cut, MODES.index(mode)))
                scheduled = capture(binary, job)
                reference, _ = replay(job, mode, [cut])
                require(reference.fingerprint() == scheduled.fingerprint(), "Scheduled trace differs")
                verdict = inspect(scheduled)
                require(
                    verdict["passed"] == (mode in INTACT),
                    f"Unexpected scheduled result {name} {verdict}",
                )
                record["tasks"][name] = dict(
                    period_ms=job.scan,
                    reset_ms=cut,
                    scans=len(scheduled.rows),
                    source=digest(st),
                    trace=scheduled.fingerprint(),
                    verdict=verdict,
                )
                print(
                    name, len(scheduled.rows), "scans", list(verdict["failures"]) or "pass", flush=True
                )
    save(out, record)
    return record


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--out", type=Path, default=ROOT / "out/iec/restart-validation.json")
    args.add_argument(
        "--package", action="store_true", help="Create a fresh source bundle before compiling"
    )
    opts = args.parse_args()
    if opts.package:
        BUNDLE.write_bytes(package())
    verify(opts.out)
