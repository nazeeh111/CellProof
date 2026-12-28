"""Generate all tables and both plots of the sensor replay article from local evidence."""

import csv
import gzip
import json
from collections import Counter, defaultdict

from cellproof.cases import ROOT
from cellproof.runtime import digest
from checks.verify import require
from experiments.retime_report import read_all, report

REPLAY = ROOT / "results/retime"
PULSES = ROOT / "results/pulses"
PAPER = ROOT / "paper/replay"


def read(base, name):
    return json.loads((base / name).read_text())


def macro(name, lines):
    if isinstance(lines, str):
        lines = [lines]
    return "\\newcommand{\\" + name + "}{%\n" + "\n".join(lines) + "%\n}\n"


def table_line(*cells):
    return "&".join(map(str, cells)) + r"\\"


def box(x, y, w, h, color):
    return (
        rf"\put({x:.3f},{y:.3f})"
        + r"{\color{"
        + color
        + r"}\rule{"
        + f"{w:.3f}pt"
        + "}{"
        + f"{h:.3f}pt"
        + "}}"
    )


def mark(x, y, label, width=0, justify="c"):
    return (
        rf"\put({x:.3f},{y:.3f})"
        + r"{\makebox("
        + str(width)
        + ",8)["
        + justify
        + "]{"
        + str(label)
        + "}}"
    )


def profile_plot(groups):
    by = defaultdict(list)
    for p in groups.values():
        by[int(p["clock"]["profile"])].append(
            int(p["milestone"]["supported"]) - int(p["clock"]["supported"])
        )
    code = [r"\setlength{\unitlength}{1pt}", r"\begin{picture}(446,99)"]
    rates = {k: 100 * sum(v) / len(v) for k, v in by.items()}
    scale = 1.45
    zero = 28
    for y in [-10, 0, 10, 20, 30, 40]:
        pos = zero + scale * y
        code.extend(
            [
                mark(0, pos - 4, "$" + str(y) + "$", 23, "r"),
                box(28, pos, 411, 0.5 if y else 0.8, "papergray" if y else "quiet"),
            ]
        )
    for j, (s, frac) in enumerate(sorted(rates.items())):
        x = 30 + 17 * j
        if frac:
            code.append(
                box(x, zero + scale * min(0, frac), 12, abs(frac) * scale, "ink" if frac > 0 else "warm")
            )
        else:
            code.append(box(x, zero - 0.65, 12, 1.3, "quiet"))
        code.append(mark(x + 6, 0, f"{s - 1200:02d}"))
    require(min(rates.values()) >= -12 and max(rates.values()) <= 45, "Resize profile plot")
    code.append(r"\end{picture}")
    return code


def pulse_plot(rows):
    colors = {"N": "papergray", "S": "slate", "V": "mint", "E": "ink", "C": "warm"}
    by = {}
    for r in rows:
        w, t = int(r["width"]), int(r["at"])
        if t > 400 or w not in (1, 5, 10, 15, 20):
            continue
        by[w, t] = {
            "empty": "E",
            "coast": "C",
            "": "N" if r["sampled"] == "0" else "S" if r["visible"] == "0" else "V",
        }[r["signature"]]
    code = [r"\setlength{\unitlength}{1pt}", r"\begin{picture}(444,85)"]
    for j, w in enumerate((1, 5, 10, 15, 20)):
        y = 16 + 13 * j
        code.append(mark(0, y, str(w), 23, "r"))
        start = 0
        while start <= 400:
            end = start + 1
            while end <= 400 and by[w, end] == by[w, start]:
                end += 1
            code.append(box(32 + start, y, end - start, 9, colors[by[w, start]]))
            start = end
    for tick in (0, 100, 200, 300, 400):
        code.append(mark(32 + tick, 2, tick))
    require(by[1, 268] == "C" and by[15, 120] == "E" and by[15, 114] == "S", "Optical example drift")
    code.append(r"\end{picture}")
    return code


def numeric_tables():
    data = report(REPLAY)
    require(data == read(REPLAY, "summary.json"), "Changed replay summary")
    groups, _, totals = read_all(REPLAY)
    require((totals["linked"], totals["calibrations"], totals["cases"]) == (1003, 8, 840), "Unit change")
    stats = data["targets"]
    primary = data["primary"]
    rows = []
    for name, title in (
        ("retuned", "Retuned"),
        ("alternate", "Alternate law"),
        ("startup", "Startup pause"),
    ):
        t = stats[name]
        d = t["total"]
        require(all(v == 0 for v in t["edited_failures"].values()), "Edited replay failed")
        require(
            all(
                x["onset_ms"] and x["onset_ms"] == x["edited_onset_ms"]
                for p in groups[name].values()
                for x in p.values()
            ),
            "Trigger lost",
        )
        rows.append(
            table_line(
                title,
                *(d[k] for k in ("clock", "ticket", "milestone", "gains", "losses")),
                t["reasons"]["clock"].get("baseline", 0),
            )
        )
    ret = stats["retuned"]
    d = ret["total"]
    require(
        [d[x] for x in ("clock", "ticket", "milestone", "both", "neither", "gains", "losses")]
        == [586, 626, 704, 573, 123, 131, 13],
        "Review paired comparison",
    )
    require(
        [primary[x] for x in ("profiles_positive", "profiles_negative", "profiles_tied")] == [18, 2, 4],
        "Review profile distribution",
    )
    require(ret["fallback"]["milestone"] == 33, "Fallback count")
    cases = list(groups["retuned"].values())
    require(sum(int(r["clock"]["legacy"]) for r in cases) == 615, "Review baseline exclusions")
    require(sum(int(r["milestone"]["legacy"]) for r in cases) == 733, "Review baseline exclusions")
    require(
        [
            sum(int(r[k]["overlap"]) for r in groups["startup"].values())
            for k in ("clock", "ticket", "milestone")
        ]
        == [371, 33, 33],
        "Startup overlap changed",
    )
    losses = Counter(
        p["milestone"]["reason"]
        for p in cases
        if p["clock"]["supported"] == "1" and p["milestone"]["supported"] == "0"
    )
    require(losses == {"no_violation": 12, "signature": 1}, "Review losses")
    text = "% Generated by python3 -m tools.replay_data from the paired audits\n"
    text += macro("TargetRows", rows)
    for key, title in [
        ("fraction", "Gain"),
        ("low", "Lower"),
        ("high", "Upper"),
        ("equal_profiles", "Balanced"),
    ]:
        text += macro(title, f"{primary[key] * 100:.2f}")
    rows = []
    for key, title in [
        ("restart", "Credit reset"),
        ("beam", "Early photoeye"),
        ("brake", "Brake timeout"),
        ("jam", "Jam latch"),
        ("servo", "Servo hold"),
        ("vision", "Camera timeout"),
        ("network", "Stale image"),
    ]:
        proj = ret["by_project"][key]
        rows.append(
            table_line(
                title, *(proj[k] for k in ("n", "clock", "ticket", "milestone", "gains", "losses"))
            )
        )
    text += macro("ProjectRows", rows)
    text += macro("ProfilePlot", profile_plot(groups["retuned"]))
    extra = read(ROOT / "evidence", "timing-lab.json")
    require(
        [extra["comparisons"][m]["applied_ms"] for m in ("clock", "ticket", "milestone")]
        == [1000, 1090, 1130],
        "Timing example",
    )
    summary, verified = read(PULSES, "summary.json"), read(PULSES, "verified.json")
    scans = events = experiments = 0
    rows = []
    for key, label in (("photoeye", "Optical"), ("communication", "Link")):
        packed = gzip.decompress((PULSES / (key + ".csv.gz")).read_bytes())
        series = list(csv.DictReader(packed.decode().splitlines()))
        v = verified[key]
        part = summary[key]
        require(
            digest(packed) == v["data_sha256"]
            and len(series) * 2 == v["matching"] == v["program_executions"],
            "Incomplete unpruned audit",
        )
        classes = len({r["group"] for r in series})
        require(
            classes == part["representatives"] == v["classes"] and len(series) == part["cases"],
            "Class count",
        )
        require(not any(r["edited_violations"] for r in series), "Pulse repair failure")
        require(sum(bool(r["violations"]) for r in series) == part["violated"], "Wrong failure fraction")
        rows.append(
            table_line(
                label,
                f"{len(series):,}",
                classes,
                f"{part['violated']:,}",
                f"{v['scans']:,}",
                f"{v['events']:,}",
            )
        )
        scans += v["scans"]
        events += v["events"]
        experiments += v["matching"]
        if key == "photoeye":
            require(
                Counter(r["signature"] for r in series) == {"empty": 9683, "coast": 526, "": 29811},
                "Optical signatures",
            )
            text += macro("PulsePlot", pulse_plot(series))
    require((scans, events, experiments) == (46808740, 1820448, 100540), "Exhaustive totals")
    cost = read(ROOT / "evidence", "pulse-cost.json")
    count = sum(summary[k]["representatives"] * 2 for k in ("photoeye", "communication"))
    require(
        cost["calls"] == dict(enumeration=count, checker_setup=count, grid=experiments, control=2)
        and count == 852
        and cost["checker"] == 101394
        and cost["total"] == 102246,
        "Check the pulse cost accounting",
    )
    require(verified["direct_permit_control"]["passed"] == [True, False], "Pause control changed")
    text += macro("GridRows", rows)
    incident = ROOT / "evidence/optical"
    gate = read(incident, "verification/beam.json")
    diag = read(incident, "beam/diagnosis.json")
    checks = read(incident, "dispatch.json")
    require(
        [diag["dispatch"][k] for k in ("sample_ms", "seat_ms", "scan_ms", "grip_ms")]
        == [268, 284, 285, 289],
        "Optical timings",
    )
    require(
        sum(t["cases"] for t in checks["optical"]) == 526
        and len(checks["optical"]) == 6
        and gate["passed"] == 268
        and gate["after"]["passed"]
        and not gate["before"]["passed"]
        and all(t["passed"] for t in gate["tests"]),
        "Optical review",
    )
    return text


if __name__ == "__main__":
    (PAPER / "tables.tex").write_text(numeric_tables())
