"""Build the manuscript's numeric tables from named, versioned evidence fields."""

import csv
import json
from hashlib import sha256
from pathlib import Path

from checks.replication import compare
from experiments.report import contrast, load, paired_laws, summarize

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
METHODS = {
    "conventional": "Conventional",
    "coverage": "Coverage-guided",
    "symbolic": "Symbolic",
    "adaptive": "Adaptive",
}
VIEWS = {
    "joint": "Joint",
    "synchronous": "Synchronous I/O",
    "fixed_scan": "Fixed scan",
    "nominal_motion": "Nominal motion",
    "collapsed": "Collapsed",
}


def require(test, info):
    if not test:
        raise ValueError(info)


def windows():
    records = json.loads((RESULTS / "windows/windows.json").read_text())
    code = [r"\setlength{\unitlength}{1pt}", r"\begin{picture}(445,73)"]
    seen = {}
    for label, key, yy in [
        ("Joint", "joint", 57),
        ("Synchronous", "synchronous", 39),
        ("Alternate", "alternate", 21),
    ]:
        v = records[key]
        with (RESULTS / "windows" / (key + ".csv")).open() as f:
            rows = list(csv.DictReader(f))
        require([int(d["pause_ms"]) for d in rows] == list(range(2001)), key + " incomplete")
        require(
            all(
                (r["fixed_good"], r["fixed_scrap"], r["physical_match"]) == ("2", "1", "1") for r in rows
            ),
            key,
        )
        seen[key] = {int(r["pause_ms"]) for r in rows if r["alert"] == "overcount"}
        require(
            len(seen[key]) == v["count"]
            and seen[key] == {t for a, b in v["ranges"] for t in range(a, b)},
            key,
        )
        code.append(r"\put(0," + str(yy) + r"){\makebox(71,7)[l]{" + label + "}}")
        code.append(r"\put(78," + str(yy) + r"){\color{papergray}\rule{320pt}{7pt}}")
        for a, b in v["ranges"]:
            x = 78 + 320 * a / 2001
            w = 320 * (b - a) / 2001
            code.append(
                r"\put(" + f"{x:.2f}," + str(yy) + r"){\color{ink}\rule{" + f"{w:.2f}pt" + "}{7pt}}"
            )
        code.append(r"\put(408," + str(yy) + r"){\makebox(26,7)[r]{" + str(v["count"]) + "}}")
    for ms in (0, 500, 1000, 1500, 2000):
        x = 78 + ms * 320 / 2000
        code.append(r"\put(" + str(int(x)) + r",3){\makebox(0,9){" + str(ms) + "}}")
    code.append(r"\end{picture}")
    require(len(seen["joint"] ^ seen["synchronous"]) == 313, "Changed disagreement count")
    require(len(seen["joint"] ^ seen["alternate"]) == 731, "Changed mismatch count")
    return "\n".join(code)


def posthoc(rows):
    """Join the selected-case checks to the original campaign before typesetting."""
    original = {
        (str(r["profile"]), r["method"], r["project"], r["view"]): r
        for r in rows
        if r["view"] in ("joint", "collapsed")
    }
    summary = json.loads((RESULTS / "transfer.json").read_text())
    counts = {}
    with (RESULTS / "transfer.csv").open() as f:
        for t in csv.DictReader(f):
            key = t["profile"], t["policy"], t["project"], t["view"]
            src = original.pop(key)
            require(src["accepted"] == int(t["originally_accepted"]), "Changed selection")
            if src["accepted"]:
                require(int(t["index"]) == src["capped"], "Changed disturbance index")
                require(t["edit_pass"] == "1" and not t["edit_failures"], "Shifted edit failed")
            keep = src["accepted"] and t["signature"] == t["shifted"] and bool(t["original_failures"])
            require(int(t["retained"]) == int(keep), "Incorrectly retained evidence")
            cell = counts.setdefault((t["project"], t["view"]), [0, 0])
            cell[0] += int(keep)
            cell[1] += src["accepted"]
    require(not original, "Incomplete stress test")
    require(
        counts["restart", "joint"] == [7, 43] and counts["restart", "collapsed"] == [15, 39],
        "Check interpretation of the restart case",
    )
    rendered = []
    for project, label in [
        ("restart", "Receipt reset"),
        ("beam", "Early eye"),
        ("brake", "Brake timeout"),
        ("jam", "Jam latch"),
        ("servo", "Servo hold"),
        ("vision", "Camera timeout"),
        ("network", "Stale image"),
    ]:
        cells = [label]
        for v in ("joint", "collapsed"):
            a, b = counts[project, v]
            require(
                summary["by_project"][project][v] == {"accepted": b, "retained": a},
                "Transfer cell changed",
            )
            cells.append(f"{a}/{b}")
        rendered.append("&".join(cells) + r"\\")
    for view, expected in [("joint", (412, 526)), ("collapsed", (388, 485))]:
        require(
            tuple(sum(c[i] for (p, v), c in counts.items() if v == view) for i in (0, 1)) == expected,
            "Transfer totals changed",
        )
    with (RESULTS / "receipt-edges.csv").open() as f:
        complete = {
            (p, law, t, d)
            for p in range(1200, 1224)
            for law in (0, 1)
            for t in range(1, 4)
            for d in (-1, 0, 1)
        }
        for t in csv.DictReader(f):
            d = int(t["offset_scans"])
            complete.remove((int(t["profile"]), int(t["alternate"]), int(t["ticket"]), d))
            require(
                int(t["pause_ms"]) == int(t["sample_scan_ms"]) + d * int(t["scan_ms"]),
                "Changed scan placement",
            )
            require(
                (t["original_failures"], t["edited_failures"]) == ("A04,A05" if d == 0 else "", ""),
                "New receipt result",
            )
    require(not complete, "Missing receipt placements")
    return rendered


def repeat_times(first):
    """Check the repeated decisions and compute the four chronological medians."""
    repeat = RESULTS / "repeat"
    check = compare(repeat / "raw")
    require(check == json.loads((repeat / "replication.json").read_text()), "Repetition mismatch")
    require(
        check["profiles"] == 24 and check["campaigns"] == 3360 and check["proposals"] == 47040,
        "Incomplete clean repetition",
    )
    _, rows, _ = load(repeat / "raw")
    with (repeat / "summary.csv").open() as f:
        stored = {(r["view"], r["method"]): r for r in csv.DictReader(f)}
    times = []
    for v in ("joint", "collapsed"):
        fresh = summarize([r for r in rows if r["view"] == v])
        require(
            all(str(val) == stored[v, "pooled"][k] for k, val in fresh.items()),
            "Wrong median in repeated summary",
        )
        times.append((first[v, "pooled"]["accepted_median_ms"], fresh["accepted_median_ms"]))
    require(times[0][0] > times[1][0] and times[0][1] < times[1][1], "Review time comparison")
    return [f"{t / 1000:.2f}" for pair in zip(*times, strict=True) for t in pair]


def numeric_tables():
    _, rows, audits = load(RESULTS / "raw")
    summary = json.loads((RESULTS / "comparison.json").read_text())
    with (RESULTS / "summary.csv").open() as f:
        archived = {(d["view"], d["method"]): d for d in csv.DictReader(f)}
    values = {}
    for view in VIEWS:
        for policy in ["pooled", *METHODS]:
            entry = summarize(
                [r for r in rows if r["view"] == view and (policy == "pooled" or r["method"] == policy)]
            )
            for k, v in entry.items():
                require(str(v) == archived[view, policy][k], (view, policy, k, v))
            values[view, policy] = entry
    require(summary["primary"] == contrast(rows), "Primary estimate changed")
    require(summary["sensitivity"] == contrast(rows, restrict=True), "Sensitivity changed")
    require(summary["first_only"] == contrast(rows, metric="first_only"), "First-only estimate changed")
    require(summary["laws"] == paired_laws(audits), "Mismatched counts changed")
    keys = {k for group in audits for k in group["candidates"]}
    require(len(keys) == 1, "More than one accepted source")
    for path in (ROOT / "evidence/incidents").glob("*/proposed.st"):
        require(sha256(path.read_bytes()).hexdigest() in keys, "Unexpected candidate")
    adaptive = [r for r in rows if r["view"] == "joint" and r["method"] == "adaptive"]
    require(
        len(adaptive) == 168
        and sum(x["capped"] == 0 for x in adaptive) == 2
        and max(x["capped"] for x in adaptive) == 7,
        "Learning attribution needs review",
    )
    pairs = {}

    def by_view(v):
        return {(r["profile"], r["project"], r["method"]): r for r in rows if r["view"] == v}

    collapsed = by_view("collapsed")
    delta = 0
    for k, now in by_view("joint").items():
        old = collapsed[k]
        pair = now["accepted"], old["accepted"]
        pairs[pair] = pairs.get(pair, 0) + 1
        if pair == (1, 1):
            delta += old["capped"] - now["capped"]
    require(
        pairs == {(1, 1): 466, (1, 0): 60, (0, 1): 19, (0, 0): 127} and delta == 124,
        "Pair decomposition changed",
    )

    def pct(d):
        return f"{d['coverage_pct']:.1f}" + r"\%"

    def row(*fields):
        return "&".join(map(str, fields)) + r"\\"

    def wrap(name, content):
        return "\\newcommand{\\" + name + "}{%\n" + "\n".join(content) + "%\n}\n"

    cells = []
    for v, label in VIEWS.items():
        d = values[v, "pooled"]
        cells.append(
            row(label, d["accepted"], d["missed"], f"{d['capped']:.2f}", d["model_false_clear"], pct(d))
        )
    text = wrap("ViewRows", cells)
    cells = []
    bars = []
    for m, label in METHODS.items():
        d = values["joint", m]
        cells.append(
            row(
                label,
                d["accepted"],
                d["missed"],
                f"{d['capped']:.2f}",
                f"{d['accepted_median_ms'] / 1000:.2f}",
                f"{d['accepted_throughput']:.2f}",
                pct(d),
            )
        )
        stat = contrast(rows, m)
        require(summary["by_policy"][m] == stat, m)
        bars.append(
            row(
                label,
                r"\axisbar{ink}{" + f"{75 * stat['estimate']:.1f}" + "}",
                f"{stat['estimate']:.2f}",
                f"$[{stat['low']:.2f},\\ {stat['high']:.2f}]$",
            )
        )
    text += wrap("PolicyRows", cells) + wrap("PolicyBars", bars)
    incident = ROOT / "evidence/incidents/restart"
    old, new = [json.loads((incident / f"{stem}.json").read_text()) for stem in ("original", "repaired")]
    require(old["events"] == new["events"], "Different physical histories")
    require(
        len(old["rows"]) == 496
        and all(a[10:24] == b[10:24] for a, b in zip(old["rows"], new["rows"], strict=True)),
        "Different input histories",
    )
    scan = []
    for ms, label in [
        (990, "Carrying piece 2"),
        (1000, "Inhibited"),
        (1070, "Resumed"),
        (1400, "After second release"),
        (2100, "Idle"),
    ]:
        a = old["rows"][ms // 10]
        b = new["rows"][ms // 10]
        require(a[0] == ms == b[0], ms)
        initial = f"{a[29]}/{a[30]}"
        if a[29:31] != a[7:9]:
            initial = r"\textcolor{warm}{" + initial + "}"
        scan.append(row(ms, label, a[23], f"{a[7]}/{a[8]}", initial, f"{b[29]}/{b[30]}"))
    text += wrap("ReplayRows", scan)
    text += wrap("WindowPlot", [windows()])
    text += wrap("TransferRows", posthoc(rows))
    names = ("FirstJoint", "FirstCollapsed", "RepeatJoint", "RepeatCollapsed")
    for key, seconds in zip(names, repeat_times(values), strict=True):
        text += wrap(key, [seconds])
    return "% Generated from raw trials and traces by tools/paper_data.py\n" + text


if __name__ == "__main__":
    (ROOT / "paper/tables.tex").write_text(numeric_tables())
