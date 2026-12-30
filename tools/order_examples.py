"""Rebuild both late-credit examples without overwriting the published artifacts."""

import json
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from cellproof.runtime import ROOT
from checks.verify import require

BASE = ROOT / "examples/independent/startup"
STATION = BASE / "FirstCycle"


def build(destination=None):
    with TemporaryDirectory(prefix="cellproof-orders-") as temporary:
        for test, kind in (("either", "pause"), ("link", "link")):
            work = Path(temporary) / kind
            subprocess.run(
                [
                    "node",
                    "tools/regression.mjs",
                    "find",
                    STATION / "FirstCycle.st",
                    work,
                    "--map",
                    STATION / "map.json",
                    "--job",
                    BASE / "order.json",
                    "--orders",
                    "--kind",
                    test,
                ],
                cwd=ROOT,
                check=True,
                stdout=subprocess.DEVNULL,
            )
            report = json.loads((work / "verdict.json").read_bytes())
            require(
                report["accepted"] and report["grades"]["total"] == (64 if kind == "pause" else 96),
                "Generated edit did not pass every panel",
            )
            (work / "verification.json").write_text(
                json.dumps(report["grades"], sort_keys=True, indent=2) + "\n"
            )
            (work / "crossed.json").write_text(
                json.dumps(report["crossed"], sort_keys=True, indent=2) + "\n"
            )
            (work / "windows.json").write_text(
                json.dumps(report["windows"], sort_keys=True, indent=2) + "\n"
            )
            outputs = {
                f"output/orders/FirstCycle-{kind}.{ext}": work / ("regression." + ext)
                for ext in ("html", "mjs")
            }
            for name in (
                "record.json",
                "order-search.json",
                "grade-context.json",
                "controller.patch",
                "proposed.st",
                "state.json",
                "verification.json",
                "crossed.json",
                "windows.json",
            ):
                outputs["evidence/orders/" + kind + "/" + name] = work / name
            for name, src in outputs.items():
                if destination is None:
                    require(
                        (ROOT / name).read_bytes() == src.read_bytes(),
                        "Order replay changed for " + name,
                    )
                else:
                    path = destination / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(src, path)
            print(kind, "verified", len(outputs), "files", flush=True)


if __name__ == "__main__":
    if len(sys.argv) > 2:
        raise SystemExit("Use python3 -m tools.order_examples [new-directory]")
    target = Path(sys.argv[1]) if len(sys.argv) == 2 else None
    if target:
        target.mkdir(mode=0o700)
    build(target)
