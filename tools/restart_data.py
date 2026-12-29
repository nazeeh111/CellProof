"""Derive the restart article's tables and totals from the audited records."""

import csv
import gzip
import json
from collections import Counter

from cellproof.cases import ROOT
from cellproof.runtime import digest
from checks.audit import EXPECTED
from checks.verify import require

FOLDER = ROOT / "results/restarts"


def load(file):
    return json.loads(file.read_text())


def numeric_tables():
    matrix = load(ROOT / "evidence/restore-matrix.json")
    summary = load(FOLDER / "summary.json")
    frozen = load(FOLDER / "frozen.json")
    for path, sha in frozen["files"].items():
        require(digest((ROOT / path).read_bytes()) == sha, "Changed protocol input")
    require(
        summary["requirements"] == EXPECTED and frozen["seed"] == summary["seed"], "Different challenge"
    )
    titles = {
        "volatile": "No state",
        "totals_first": "Totals first",
        "ticket_first": "ID first",
        "truncated": "Three bits",
        "late": "One scan late",
        "blind": "No side input",
        "number": "Receipt number",
        "tray": "Receipt and tray",
    }
    stats = {k: Counter() for k in titles}
    count = Counter()
    for name in ("primary", "reserved"):
        panel = summary[name]
        records = gzip.decompress((FOLDER / (name + ".csv.gz")).read_bytes())
        raw = gzip.decompress((FOLDER / (name + ".jsonl.gz")).read_bytes())
        require(
            digest(records) == panel["audit_sha256"] and digest(raw) == panel["raw_sha256"],
            "Bad panel digest",
        )
        rows = list(csv.DictReader(records.decode().splitlines()))
        require(
            len(rows) == panel["closed_loops"] and len(raw.splitlines()) == panel["jobs"], "Panel length"
        )
        count["loops"] += len(rows)
        count["scans"] += sum(int(r["scans"]) for r in rows)
        for k in titles:
            values = panel["by_mode"][k]
            for schedule in ("once", "every"):
                block = [r for r in rows if r["mode"] == k and r["schedule"] == schedule]
                passed = sum(int(v["passed"]) for v in block)
                require(
                    passed == values[schedule]["passed"] and len(block) == panel["jobs"], "Pass count"
                )
                require(all(int(v["reference_pass"]) for v in block), "Failed reference")
                stats[k][schedule] += passed
                if schedule == "once":
                    hits = sum(int(r["credit_probes"]) for r in block)
                    require(
                        hits == values["credit_errors"]
                        and sum(int(r["scans"]) - 1 for r in block) == values["boundaries"],
                        "Wrong probe total",
                    )
                    stats[k]["hits"] += hits
                    count["probes"] += values["boundaries"]
                else:
                    hidden = sum(int(r["final_match"]) * (1 - int(r["passed"])) for r in block)
                    require(hidden == values[schedule]["hidden"], "Hidden discrepancy")
                    stats[k]["hidden"] += hidden
                if k in ("blind", "number", "tray"):
                    require(all(int(r["same"]) for r in block), "Altered closed loop")
    require(count == dict(loops=14400, scans=10099616, probes=5042608), "Panel dimensions changed")
    profile = []
    for k, label in titles.items():
        v = stats[k]
        profile.append(
            label + " & " + " & ".join(f"{v[x]:,}" for x in ("hits", "once", "every", "hidden"))
        )
    families = []
    for name, label in (
        ("binary_fields", "Separate binary fields"),
        ("triangle", "Triangular index"),
        ("blind", "No side input"),
        ("number", "Receipt number"),
        ("tray", "Receipt and tray"),
    ):
        item = matrix[name]
        n = sum(bool(r["intermediate"]) for r in item["edges"])
        mixed = sum(len(r["intermediate"]) for r in item["edges"])
        if name in ("blind", "number", "tray"):
            require(
                item["compiled_first_scans"] == 1218560 and item["legal_tuples"] == 85 and mixed == 0,
                "First-scan checks",
            )
            bits = item["bits"]
        else:
            bits = 6 if name == "binary_fields" else 5
        families.append(f"{label} & {bits} & {n} & {mixed}")
    age = load(FOLDER / "prediction.json")
    times = list(csv.DictReader((FOLDER / "blackout.csv").read_text().splitlines()))
    require(
        len(times) == 264
        and sum(int(r["predicted"]) for r in times) == 18
        and all(int(r["predicted"]) + int(r["late_pass"]) == 1 for r in times),
        "Age check",
    )
    require(
        age["link"]["intact_pass"] == 264
        and age["link"]["minimal"]["faults"] == [dict(kind="link", at=623, span=15)],
        "Link trial",
    )
    late = load(FOLDER / "limits.json")
    require(late["late_failures"] == [[0, 0, 0], [0, 88, 0], [0, 0, 0]], "Perturbation window")
    line = load(FOLDER / "line.json")
    require(
        line["data"] == digest(gzip.decompress((FOLDER / "line.csv.gz").read_bytes()))
        and line["passed"] == dict(warm=378, volatile=6, blind=378, number=378, tray=378),
        "Independent line",
    )

    def macro(name, rows):
        return "\\newcommand{\\" + name + "}{%\n" + "\\\\\n".join(rows) + "\\\\%\n}\n"

    return (
        "%% Generated by tools.restart_data from audited simulation records\n"
        + macro("ProfileRows", profile)
        + macro("BitRows", families)
    )


if __name__ == "__main__":
    (ROOT / "paper/restart/tables.tex").write_text(numeric_tables())
