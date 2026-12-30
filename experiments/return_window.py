"""Direct MATIEC comparisons for the post-study return-window experiment."""

import argparse
import gzip
from pathlib import Path
from tempfile import TemporaryDirectory

from cellproof.adapter import compile_mapped
from cellproof.cases import Case
from cellproof.runtime import ROOT, canonical, simulate
from checks.order_results import EVIDENCE, STATION, read
from checks.verify import require
from checks.window import verification

ARCHIVE = ROOT / "results/return-window"
ROLES = ("shifted", "isolated", "engineer", "proposed")


def source(role, kind):
    paths = {
        "engineer": STATION / "engineer.st",
        "proposed": EVIDENCE / kind / "proposed.st",
        "shifted": ROOT / "tests/fixtures/shifted-fix.st",
        "isolated": ROOT / "tests/fixtures/isolated-fault.st",
    }
    return paths[role].read_bytes().decode()


def record(kind, role, folder, compare, fresh):
    doc = read(EVIDENCE / kind / "record.json")
    c = Case.from_dict(doc["job"])
    a, b = (compile_mapped(s, doc["mapping"], c.scan) for s in (doc["source"], source(role, kind)))
    control = simulate(a, c.without(0))
    require(canonical(control.export()) == canonical(doc["control"]), "Healthy return changed")
    rows = []

    def emit(f, result):
        rows.append(canonical(dict(at=f.at, span=f.span, **result)))

    p = verification(a, b, c, control, doc["signature"]["ticket"], emit, reuse=not fresh)
    name = f"{kind}-{role}.jsonl.gz"
    lines = ("\n".join(rows) + "\n").encode()
    if compare:
        require(lines == gzip.decompress((ARCHIVE / name).read_bytes()), "Changed raw history " + name)
    with (folder / name).open("xb") as f:
        f.write(gzip.compress(lines, mtime=0))
    print(kind, role, p["passed"], "of", p["total"], "placements passed", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out", type=Path, help="Preserve raw files here. Never overwrites observations."
    )
    parser.add_argument("--compare", action="store_true")
    parser.add_argument("--fresh", action="store_true", help="Repeat even byte-identical audits")
    parser.add_argument("--role", choices=ROLES, action="append")
    args = parser.parse_args()
    if not (args.compare or args.out):
        parser.error("Choose --compare or a fresh --out path")
    with TemporaryDirectory(prefix="cellproof-return-grid-") as tmp:
        destination = args.out or Path(tmp)
        destination.mkdir(exist_ok=True, parents=True)
        for mode in ("pause", "link"):
            for edit in args.role or ROLES:
                record(mode, edit, destination, args.compare, args.fresh)
