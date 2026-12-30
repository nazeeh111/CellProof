"""Recompute the post-study receipt timing results from individual observations.

The audit reads archived reports by default. Supply --rerun for fresh MATIEC
replays of the recorded discovery and every rejected edit. Use the separate
experiments.return_window command to repeat all eight raw placement files.
"""

import argparse
import gzip
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from cellproof.cases import ROOT, Case
from cellproof.runtime import canonical, digest
from checks import grades, orders, sweep, window
from checks.audit import EXPECTED
from checks.order_results import EVIDENCE, INPUT, WIRING, read
from checks.verify import require

DATA = ROOT / "results/return-window"
BASE = "97c723688e53c63d987e9bbd898e0c4644177ebb"
FIXTURES = ROOT / "tests/fixtures"
EDITS = {
    "shifted": FIXTURES / "shifted-fix.st",
    "isolated": FIXTURES / "isolated-fault.st",
    "combined": FIXTURES / "grade-delay.st",
}
KINDS = ("pause", "link")
COMPACT = ("passed", "total", "remaining_wrong", "regressions", "at_recorded_start")


def parse(kind, role, case, bounds):
    """Enforce one row per legal interval, including every passing row."""
    raw = gzip.decompress((DATA / f"{kind}-{role}.jsonl.gz").read_bytes())
    stream = map(json.loads, raw.splitlines())
    rows = []
    for f, v in zip(window.placements(bounds), stream, strict=True):
        require((v.pop("at"), v.pop("span")) == (f.at, f.span), "Reordered or missing placement")
        require(
            v["original"] in ("pass", "wrong")
            and v["edit"] in ("pass", "wrong")
            and v["final"] == v["physical"] == [4, 1]
            and v["credited"] == (4 if v["edit"] == "wrong" else 5)
            and 3807 < v["at_ms"] <= v["home_ms"] <= v["limit_ms"] == 6150 + f.span,
            "Incomplete production or wrong disposition",
        )
        rows.append(v)
    return window.summarize(case, bounds, rows), digest(raw)


def evidence(kind):
    doc = read(EVIDENCE / kind / "record.json")
    case = Case.from_dict(doc["job"])
    ticket = doc["signature"]["ticket"]
    d = next(t for t, name, n, _ in doc["control"]["events"] if name == "deposit" and n == ticket)
    eligible = next(r[0] for r in doc["control"]["rows"] if r[10] and r[11] and r[23] == ticket)
    bounds = dict(
        kind=kind,
        ticket=ticket,
        release_ms=d,
        eligible_ms=eligible,
        end_ms=d + (case.cycle + (1 + ticket % 3) * 23 * case.mismatch) * 3 // 10,
    )
    require((ticket, d, eligible, bounds["end_ms"]) == (5, 3807, 3825, 3935), "Shifted anchors")
    old = read(DATA / f"earlier/{kind}-native.json.gz")
    portable = read(DATA / f"earlier/{kind}-node.json")
    challenge = old["additional"]
    held = gzip.decompress((DATA / "earlier/challenge.jsonl.gz").read_bytes())
    require(
        old["accepted"]
        and portable["accepted"]
        and portable["original"] == doc["signature"]
        and old["candidate_sha256"] == challenge["candidate"]
        and challenge["raw"] == digest(held)
        and challenge["total"] == challenge["passed"] == len(held.splitlines()) == 352
        and all(json.loads(row)["passed"] for row in held.splitlines()),
        "Missing earlier false pass",
    )
    reports = {}
    for role, path in EDITS.items():
        native = read(DATA / f"{kind}-{role}-native.json.gz")
        node = read(DATA / f"{kind}-{role}-node.json")
        require(
            native["requirements"] == EXPECTED
            and not native["accepted"]
            and not node["accepted"]
            and native["candidate_sha256"] == digest(path.read_bytes())
            and native["original_sha256"] == digest(INPUT.read_bytes())
            and native["mapping_sha256"] == digest(canonical(read(WIRING)))
            and native["trace"] == digest(canonical(doc["original"]))
            and native["wrong_credit"] == node["original"] == doc["signature"]
            and native["original_packets"]["transactions"]
            == native["edited_packets"]["transactions"]
            == 1768
            and native["same_motion_and_inputs"]
            and node["motion_unchanged"]
            and node["passed"] == node["total"] == native["passed"] == len(native["tests"]) == 162,
            "Unmatched controller, map, timing or trace",
        )
        for panel, field, n in [
            ("orders", "order_checks", 504),
            ("grades", "grade_checks", 64 if kind == "pause" else 96),
        ]:
            tests = native[panel]
            require(
                tests["total"] == tests["passed"] == len(tests["tests"]) == n
                and all(row["passed"] for row in tests["tests"])
                and node[field] == dict(total=n, passed=n),
                "Failed an earlier panel",
            )
        if role == "shifted":
            require(
                {k for k in old.keys() | native.keys() if old.get(k) != native.get(k)}
                == {"additional", "windows", "accepted"},
                "Earlier tests changed",
            )
        grids = native["windows"]
        require(
            set(grids) == set(KINDS)
            and node["return_windows"]
            == {mode: {key: g[key] for key in COMPACT} for mode, g in grids.items()},
            "Portable timing results diverge",
        )
        issue = next((grids[m]["first"] for m in (kind, *KINDS) if grids[m]["first"]), None)
        if role == "combined":
            cross = native["crossed"]
            issue = cross["first"]
            require(
                all(g["passed"] == g["total"] == 2133 for g in grids.values())
                and node["other_orders"] == {"checked": 9513, "complete": False}
                and not cross["complete"]
                and cross["checked"] == 9513
                and issue["job"]["lot"] == "GGGRR"
                and issue["job"]["faults"] == [dict(kind="pause", at=3816, span=55)]
                and issue["at_ms"] == 3879
                and issue["physical"] == issue["final"] == [3, 2],
                "Changed grade and timing interaction",
            )
        require(
            issue
            and issue == node["first_failure"]
            and issue["edit"] == "wrong"
            and issue["credited"] == 4,
            "Different reason for rejection",
        )
        reports[role] = grids
    raw = {}
    expected = read(EVIDENCE / kind / "windows.json")[kind]
    values = {}
    for role in ("engineer", "proposed", "isolated", "shifted"):
        result, raw[role] = parse(kind, role, case, bounds)
        target = expected if role in ("engineer", "proposed") else reports[role][kind]
        require(
            canonical(result) == canonical(target)
            and result["total"] == 2133
            and result["remaining_wrong"] + result["passed"] == 2133
            and result["regressions"] == 0,
            "Native observation differs from the exported map",
        )
        values[role] = result["remaining_wrong"]
    require(reports["combined"][kind] == expected, "Incomplete edit lost its original-order match")
    child = read(DATA / f"{kind}-follow-up.json.gz")
    shifted = reports["shifted"][kind]["at_recorded_start"]
    f = shifted["job"]["faults"][0]
    require(
        child["source"] == EDITS["shifted"].read_text()
        and child["mapping"] == doc["mapping"]
        and child["initial"] == child["job"] == shifted["job"]
        and child["request"]["seed"] == f
        and child["signature"]["at"] == shifted["at_ms"]
        and child["original"]["rows"][-1][29:32] == [4, 1, 5],
        "Follow-up differs",
    )
    cross = read(EVIDENCE / kind / "crossed.json")
    require(
        cross["complete"]
        and not cross["first"]
        and cross["checked"] == 132246
        and [o["lot"] for o in cross["orders"]] == [s for s in grades.words(5) if s != case.lot]
        and all(
            row["pause"] == row["link"] == 2133
            and row["release_ms"] == d
            and row["end_ms"] == bounds["end_ms"]
            and row["eligible_ms"] == eligible
            for row in cross["orders"]
        ),
        "Missing crossed grade history",
    )
    return dict(
        original_wrong=expected["original_wrong"],
        total=expected["total"],
        wrong=values,
        raw_sha256=raw,
        first_width=f["span"],
        at_ms=shifted["at_ms"],
        shorter=child["search"]["shorter"],
        other_placements=cross["checked"],
    )


def search():
    doc = read(DATA / "search-case.json.gz")
    trace = read(DATA / "search-trace.json.gz")
    isolated = digest(EDITS["isolated"].read_bytes())
    require(
        trace["trace"] == digest(canonical(doc["original"]))
        and trace["wrong_credit"] == doc["signature"]
        and trace["original_packets"]["transactions"] == 1768
        and trace["shorter_intervals"] == 702,
        "Search case was not reproduced",
    )
    for name in ("sparse", "search"):
        log = read(DATA / ("sparse.json.gz" if name == "sparse" else "search.json"))
        check = read(DATA / (name + "-native.json"))
        require(
            check["log_sha256"] == digest(canonical(log))
            and check["requirements"] == EXPECTED
            and check["source_sha256"] == isolated
            and check["mapping_sha256"] == digest(canonical(doc["mapping"]))
            and check["healthy"] == check["orders"] == len(log["orders"]),
            "Invalid search ledger",
        )
        if name == "sparse":
            require(
                log["disturbances"] == check["disturbances"] == 992
                and not check["screen"]
                and not log["hit"]
                and len(log["orders"]) == 124,
                "Quick screen changed",
            )
    require(
        check["first"] == log["hit"] == dict(lot="GGGRG", ticket=5, kind="pause", at=3816, span=37)
        and check["placements"]
        == log["placements"]
        == sum(r["placements"] for r in log["windows"])
        == 76317
        and len(log["orders"]) == 31
        and log["simulations"] == 31 + sum(r["simulations"] for r in log["windows"]) == 5432,
        "Incomplete expanded search",
    )
    return dict(
        orders=31,
        placements=check["placements"],
        simulations=log["simulations"],
        first=log["hit"],
        at_ms=trace["wrong_credit"]["at"],
        shorter=trace["shorter_intervals"],
    )


def summary():
    data = {kind: evidence(kind) for kind in KINDS}
    total = sum(data[k]["total"] for k in KINDS) + data["pause"]["other_placements"]
    require(total == 136512, "Incomplete grade and return experiment")
    return dict(
        **data, earlier_revision=BASE, search=search(), orders=32, per_edit=total, requirements=EXPECTED
    )


def rerun():
    src = EDITS["isolated"].read_text()
    binding = read(WIRING)
    records = read(DATA / "search-case.json.gz")
    require(
        orders.verify(src, binding, read(DATA / "sparse.json.gz")) == read(DATA / "sparse-native.json"),
        "Different sparse search",
    )
    require(
        sweep.verify(src, binding, read(DATA / "search.json"), records)
        == read(DATA / "search-native.json"),
        "Different timing search",
    )
    with TemporaryDirectory(prefix="cellproof-return-") as tmp:
        f = Path(tmp) / "replay.json"
        result = Path(tmp) / "out.json"
        f.write_text(canonical(records))
        subprocess.run(
            [
                sys.executable,
                "-m",
                "checks.dropin",
                f,
                "--original",
                EDITS["isolated"],
                "--wire",
                "--out",
                result,
            ],
            cwd=ROOT,
            check=True,
        )
        require(read(result) == read(DATA / "search-trace.json.gz"), "Different native discovery trace")
        for kind in KINDS:
            for role, source in EDITS.items():
                # A new output and process avoid stale evidence and shared TCP timer phase.
                dest = Path(tmp) / f"{kind}-{role}.json"
                run = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "checks.dropin",
                        EVIDENCE / kind / "record.json",
                        "--original",
                        INPUT,
                        "--fix",
                        source,
                        "--wire",
                        "--out",
                        dest,
                    ],
                    cwd=ROOT,
                )
                require(
                    run.returncode == 1
                    and dest.exists()
                    and read(dest) == read(DATA / f"{kind}-{role}-native.json.gz"),
                    "Different native rejection " + kind + "/" + role,
                )
                print(kind, role, "full native report reproduced", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rerun", action="store_true")
    args = parser.parse_args()
    result = summary()
    require(read(DATA / "summary.json") == result, "Changed return results")
    print(json.dumps(result, indent=2, sort_keys=True), flush=True)
    if args.rerun:
        rerun()
