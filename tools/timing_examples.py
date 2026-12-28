"""Group the 840 distinct replay comparisons for browsing, never for policy selection."""

import csv
import gzip
import json

from cellproof.cases import ROOT
from cellproof.runtime import digest


def catalog():
    folder = ROOT / "results/retime"
    receipt = json.loads((folder / "checks.json").read_text())
    if digest((folder / "audit.csv").read_bytes()) != receipt["audit_sha256"]:
        raise ValueError("Timing audit drift")
    classes = {}
    with (folder / "audit.csv").open() as f:
        for row in csv.DictReader(f):
            if row["target"] == "retuned" and row["policy"] in ("clock", "milestone"):
                verdict = classes.setdefault(row["id"], dict())
                verdict[row["policy"]] = row["reason"]

    def tagged(key):
        pair = classes.pop(key)
        if "baseline" in pair.values():
            return "control"
        a, b = pair["clock"] == "supported", pair["milestone"] == "supported"
        return ("both" if b else "clock") if a else ("milestone" if b else "neither")

    profiles = {}
    cases = {}
    for seed in range(1200, 1224):

        def load(part):
            return json.loads(gzip.decompress((folder / f"{part}/{seed}.json.gz").read_bytes()))

        src, live = load("source"), load("live")
        profiles[seed] = [src["nominal"], live["targets"]["retuned"]]
        for t in src["entries"]:
            fault = t["disturbance"]
            cases.setdefault(t["project"], []).append(
                [seed, fault["kind"], fault["at"], fault["span"], tagged(t["id"])]
            )
    if classes or sum(map(len, cases.values())) != 840:
        raise ValueError("Missing retuned comparisons")
    return dict(profiles=profiles, cases=cases)


def photoeye():
    base = ROOT / "results/pulses"
    folder = ROOT / "evidence/optical/beam"
    incident = json.loads((folder / "diagnosis.json").read_text())
    log = json.loads((ROOT / "evidence/optical/verification/beam.json").read_text())
    raw = gzip.decompress((base / "photoeye.csv.gz").read_bytes())
    model = json.loads((base / "photoeye.json").read_text())
    proof = json.loads((base / "verified.json").read_text())["photoeye"]
    if (
        digest(raw) != model["csv_sha256"]
        or proof["data_sha256"] != digest(raw)
        or proof["matching"] != 80040
        or log["passed"] != 268
        or log["before"]["passed"]
        or not log["after"]["passed"]
        or not all(t["passed"] for t in log["tests"])
    ):
        raise ValueError("Unverified optical map")
    for name in ("controller.patch", "proposed.st"):
        if (folder / name).read_bytes() != (ROOT / "evidence/incidents/beam" / name).read_bytes():
            raise ValueError("Different gallery source edit")
    # Store one portable classification per *integer* pulse, not an
    # interpolation. Full raw histories can be re-run with the same plant.
    tiles = [bytearray(b"?" * 2001) for _ in range(20)]
    for r in csv.DictReader(raw.decode().splitlines()):
        if r["edited_violations"]:
            raise ValueError("Unresolved optical case")
        label = {
            "coast": "C",
            "empty": "E",
            "": ("N" if r["sampled"] == "0" else "S" if r["visible"] == "0" else "V"),
        }[r["signature"]]
        a, w = int(r["at"]), int(r["width"])
        if tiles[w - 1][a] != ord("?"):
            raise ValueError("Duplicate pulse")
        tiles[w - 1][a] = ord(label)
    if any(ord("?") in row for row in tiles):
        raise ValueError("Missing pulse")
    return dict(
        base=model["base"],
        rows=[row.decode() for row in tiles],
        incident=incident,
        qualified=log["passed"],
        audit="evidence/optical/verification/beam.json",
    )
