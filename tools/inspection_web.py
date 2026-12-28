"""Bundle the camera study's period-specific programs and line configurations."""

import gzip
import json

from cellproof.cases import ROOT
from cellproof.runtime import digest
from checks.audit import EXPECTED

BASE = ROOT / "results/inspection"


def cases(sources):
    receipt = json.loads((BASE / "demo/verification.json").read_text())
    manifest = json.loads((BASE / "manifest.json").read_text())
    if receipt["requirements"] != EXPECTED or receipt["bundle"] != digest(
        (ROOT / "output/inspection-projects.zip").read_bytes()
    ):
        raise ValueError("Inspection bundle drift")
    catalog = {}
    for design in ("restart", "edge"):
        block, edits = {}, {}
        for f in sorted((BASE / "programs" / design).glob("wait-*.st")):
            wait = int(f.stem[5:])
            text = f.read_text()
            if manifest["sources"][f.relative_to(BASE).as_posix()] != digest(text):
                raise ValueError("Different inspection block")
            if text not in sources:
                sources.append(text)
            block[wait] = sources.index(text)
            if wait:
                edits[wait] = f.with_suffix(".patch").read_text()
        catalog[design] = dict(variants=block, patches=edits)
    lines = []
    for p in range(4, 26):
        raw = gzip.decompress((BASE / f"raw/{p:02d}.json.gz").read_bytes())
        if digest(raw) != manifest["observations"][str(p)]:
            raise ValueError("Different inspection profiles")
        for d in json.loads(raw):
            if d["design"] == "restart":
                lines.append(d["trials"]["clean"]["case"])
            elif lines[-1] != d["trials"]["clean"]["case"]:
                raise ValueError("Unmatched inspection jobs")
    if len(lines) != 88:
        raise ValueError("Incomplete operating points")
    return dict(programs=catalog, lines=lines)
