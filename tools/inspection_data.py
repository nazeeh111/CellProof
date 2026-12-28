"""Recompute the inspection paper from the reconstructed panel, limits and counterexamples."""

import csv
import gzip
import json
from collections import Counter
from statistics import median

from cellproof.cases import ROOT
from cellproof.runtime import digest
from checks.audit import EXPECTED
from checks.verify import require
from tools.replay_data import box, macro, mark, table_line

BASE = ROOT / "results/inspection"
PAPER = ROOT / "paper/inspection"
PROGRAMS = ("immediate", "two", "uniform", "timed")
CONDITIONS = (
    ("clean", "Pause only"),
    ("pulse", "1 ms error"),
    ("burst", "8 ms error"),
    ("drop", "Link outage"),
    ("held", "8 ms error and outage"),
)


def read(path):
    return json.loads(path.read_text())


def certified(name):
    receipt = read(ROOT / "evidence" / f"camera-{name}.json")
    raw = gzip.decompress((ROOT / f"results/camera-{name}.json.gz").read_bytes())
    require(
        digest(raw) == receipt["data"] and receipt["requirements"] == EXPECTED, "Inconsistent coverage"
    )
    return receipt, json.loads(raw)


def margins(rows):
    group = {}
    for p in range(4, 26):
        values = []
        for rule in ("timed", "uniform"):
            delta = [
                int(r["limit_ms"]) - int(r["home_ms"])
                for r in rows
                if int(r["period"]) == p and r["rule"] == rule
            ]
            require(len(delta) == 40, "Imbalanced throughput plot")
            values.append(min(delta))
        group[p] = values
    require(
        min(z[0] for z in group.values()) == 524 and min(z[1] for z in group.values()) == -166,
        "Review completion margin",
    )
    require([p for p, x in group.items() if x[1] < 0] == [22, 23, 24, 25], "Different late settings")
    code = [r"\setlength{\unitlength}{1pt}", r"\begin{picture}(447,136)"]
    scale = 0.109
    baseline = 43
    for y in [-200, 0, 200, 400, 600, 800]:
        level = baseline + y * scale
        code.extend(
            [
                mark(0, level - 4, "$" + str(y) + "$", 27, "r"),
                box(31, level, 409, 0.55 if y else 0.8, "grid" if y else "grayline"),
            ]
        )
    for i, (p, bars) in enumerate(group.items()):
        x = 34 + i * 18.4
        code.extend(
            [
                mark(x + 6, 1, p),
                box(x, baseline, 6, scale * bars[0], "ink"),
                box(x + 7, baseline + min(bars[1], 0) * scale, 6, scale * abs(bars[1]), "warm"),
            ]
        )
    return [*code, r"\end{picture}"]


def numeric_tables():
    audited = read(BASE / "summary.json")
    require(audited["requirements"] == EXPECTED, "Original requirements are mandatory")
    for f, tag in (("audit.csv", "audit_sha256"), ("reserved.json", "reserved_sha256")):
        require(digest((BASE / f).read_bytes()) == audited[tag], "Changed observations")
    with (BASE / "audit.csv").open() as f:
        rows = list(csv.DictReader(f))

    def identity(r):
        return r["period"], r["load"], r["law"], r["design"]

    require(
        len(rows) == len({(*identity(r), r["rule"], r["condition"]) for r in rows}) == 3520,
        "Bad panel size",
    )
    passes = []
    delta = []
    total = Counter()
    for cond, label in CONDITIONS:
        subset = [r for r in rows if r["condition"] == cond]
        base = {identity(r): int(r["home_ms"]) for r in subset if r["rule"] == "immediate"}
        observed = []
        paired = []
        for key in PROGRAMS:
            group = [r for r in subset if r["rule"] == key]
            stat = audited["by_condition"][cond][key]
            summary = (
                sum(not r["failed"] for r in group),
                sum(int(r["wrong"]) for r in group),
                sum(int(r["home_ms"]) > int(r["limit_ms"]) for r in group),
            )
            require(
                len(group) == len(base) == 176
                and sum(summary) == 176
                and summary == tuple(stat[n] for n in ("passed", "wrong_routes", "late")),
                "Review panel",
            )
            require(
                all(
                    (r["wrong"] == "1") == ("A02" in r["failed"])
                    and ((r["failed"] == "A05") == (int(r["home_ms"]) > int(r["limit_ms"])))
                    for r in group
                ),
                "Review failure categories",
            )
            delay = median(int(r["home_ms"]) - base[identity(r)] for r in group)
            require(delay == stat["delta_home_ms"], "Changed time estimate")
            if key != "immediate":
                paired.append(f"{delay:g}")
            observed.append(summary[0])
            total[key] += summary[0]
        passes.append(table_line(label, *observed))
        delta.append(table_line(label, *paired))
    require(tuple(total[k] for k in PROGRAMS) == (449, 596, 842, 880), "Different panel counts")
    passes.append(r"\midrule " + table_line("Total", *(total[k] for k in PROGRAMS)))
    for rule, total_ms in (("immediate", 450638), ("timed", 475591)):
        controls = [r for r in rows if r["condition"] == "clean" and r["rule"] == rule]
        require(
            len(controls) == 176
            and all(not r["failed"] for r in controls)
            and sum(int(r["home_ms"]) for r in controls) == total_ms,
            "Throughput changed",
        )
    final_case = sorted(
        (r["design"], r["rule"], r["home_ms"], r["limit_ms"])
        for r in rows
        if (r["period"], r["condition"], r["load"], r["law"]) == ("25", "clean", "1", "1")
        and r["rule"] in ("timed", "uniform")
    )
    require(
        final_case
        == sorted(
            (d, r, t, "3811")
            for d in ("restart", "edge")
            for r, t in (("timed", "3064" if d == "restart" else "3114"), ("uniform", "3889"))
        ),
        "Late job differs",
    )
    short = [r for r in rows if r["condition"] == "pulse" and r["rule"] == "two" and r["failed"]]
    require(
        len(short) == 54
        and all(r["wrong_samples"] == "1" and int(r["affected_scans"]) >= 2 for r in short),
        "Check sample reuse",
    )
    holdouts = read(BASE / "reserved.json")
    for name in ("restart", "edge"):
        jobs = [r for r in holdouts if r["design"] == name]
        require(len(jobs) == 268 and all(not r["failed"] for r in jobs), "Held jobs")
    require(
        sum(int(r["scans"]) for r in rows) == 1572800 and sum(int(r["events"]) for r in rows) == 71115,
        "Review panel execution",
    )
    ledger = read(ROOT / "evidence/camera-ledger.json")
    routes = [r for r in rows if r["wrong"] == "1"]
    require(
        len(routes) == 715
        and all(
            r["failed"] == "A02,A04,A05,A07"
            and r["physical_good"] == r["booked_good"]
            and r["physical_reject"] == r["booked_reject"]
            for r in routes
        ),
        "Incorrect route attribution",
    )
    require(
        ledger["requirements"] == EXPECTED
        and ledger["wrong_route_jobs"]
        == dict(
            jobs=715,
            scans=sum(int(r["scans"]) for r in routes),
            deposits=3 * 715,
            ledger_discrepancies=0,
            A02=715,
            A04=715,
            A05=715,
            A07=715,
        ),
        "Actual deposit ledger",
    )
    limits, raw = certified("bounds")
    counts = Counter()
    for d in raw:
        p = d["case"]["scan"]
        k = (49 + p) // p
        require(limits["by_period"][str(p)] == k, "Separation")
        require(
            {(r["wait"], r["width"]) for r in d["trials"]}
            == {(j, w) for j in range(k + 1) for w in (0, 8)},
            "Incomplete test of shorter waits",
        )
        for t in d["trials"]:
            label = "controls" if not t["width"] else "threshold" if t["wait"] == k else "shorter"
            require(t["passed"] == (label != "shorter"), "Bound does not hold")
            counts[label] += 1
    require(
        counts == limits["counts"] == dict(controls=264, shorter=220, threshold=44),
        "Wrong threshold panel",
    )
    minima, cases = certified("minima")
    require(
        len(cases["index"]) == 753
        and len(cases["witnesses"]) == 359
        and minima["moves"] == 710
        and minima["linked"] == dict(route=715, late=38),
        "Reductions",
    )
    demo = read(BASE / "demo/verification.json")
    for project in demo["programs"].values():
        d = project["trials"]
        require(project["first_new_input_ms"] == 300 and project["scans"] == 391, "Distinguishing event")
        require(
            all(d[k + "-other"]["observation"] == d[k + "-persistent"]["observation"] for k in PROGRAMS),
            "Persistent error",
        )
        require(
            d["edge-7-burst"]["first_pick_ms"] == 329
            and d["edge-7-burst"]["sample_ms"] == 287
            and d["edge-8-burst"]["first_pick_ms"] == 406,
            "Inclusive receiver age",
        )
    traces = demo["programs"]["restart"]["trials"]
    example = []
    for key, label in zip(PROGRAMS, ("Original", "Two scans", "Fixed wait", "Timed wait"), strict=True):
        r = traces[key + "-pulse"]
        require(
            (r["observation"] == traces[key + "-other"]["observation"]) == (key in ("two", "immediate")),
            "Check equal observation histories",
        )
        example.append(
            table_line(
                label,
                r["first_pick_ms"],
                r["grip_ms"],
                r["contract"]["home_ms"],
                "Reject" if r["physical"] == [0, 1] else "Good",
            )
        )
    return (
        "%% Generated by tools.inspection_data from the original observations\n"
        + macro("ExampleRows", example)
        + macro("PanelRows", passes)
        + macro("DelayRows", delta)
        + macro("MarginPlot", margins(rows))
    )


if __name__ == "__main__":
    (PAPER / "tables.tex").write_text(numeric_tables())
