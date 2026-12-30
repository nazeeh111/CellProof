"""Read the late-receipt study or rerun the native comparisons from the frozen examples."""

import argparse
import difflib
import gzip
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from cellproof.runtime import ROOT, canonical, digest
from checks import grades, mapping, orders, reserve
from checks.audit import EXPECTED
from checks.verify import require

BASE = ROOT / "examples/independent/startup"
STATION = BASE / "FirstCycle"
EVIDENCE = ROOT / "evidence/orders"
RESULTS = ROOT / "results/orders"
INPUT = STATION / "FirstCycle.st"
WIRING = STATION / "map.json"
EDITS = {"narrow": ROOT / "tests/fixtures/narrow-fix.st", "engineer": STATION / "engineer.st"}


def read(path):
    raw = path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix == ".gz" else raw)


def issue(kind):
    folder = EVIDENCE / kind
    record = read(folder / "record.json")
    require(
        record["source"].encode() == INPUT.read_bytes() and record["mapping"] == read(WIRING),
        "Changed binding",
    )
    diff = "".join(
        difflib.unified_diff(
            record["source"].splitlines(True),
            (folder / "proposed.st").read_text().splitlines(True),
            "a/FirstCycle.st",
            "b/FirstCycle.st",
        )
    )
    require(diff and diff == (folder / "controller.patch").read_text(), "Patch and proposal differ")
    job = record["job"]
    require(
        job["lot"] == "GGGRG"
        and job["scan"] == 9
        and job["bus"] == 11
        and record["signature"]["kind"] == kind
        and record["signature"]["ticket"] == 5
        and record["signature"]["credited"] == 4,
        "Different late credit",
    )
    screen = read(RESULTS / (kind + "-screen.json"))
    log = read(folder / "order-search.json")
    require(
        screen["log_sha256"] == digest(canonical(log))
        and screen["reduced"] == record["signature"]
        and screen["screen"] == log["hit"]
        and screen["orders"] == len(log["orders"]) == 31
        and screen["healthy"] == 31
        and screen["disturbances"] == sum(len(o["tests"]) for o in log["orders"]),
        "Different order search",
    )
    panel = read(folder / "grade-context.json")
    require(panel["signature"] == record["signature"] and panel["job"] == job, "Unexpected context")
    compact = grades.patterns(job["lot"], panel["rows"])
    require(
        all(panel[k] == v for k, v in compact.items())
        and compact["supports"] == ["***R*"]
        and compact["exact"]
        and compact["matches"] == 16
        and compact["passing"] == 16,
        "Incorrect grade attribution",
    )
    require(
        all(r["credited"] == (4 if r["lot"][3] == "R" else 5) for r in panel["rows"]),
        "Observation mismatch",
    )
    previous = read(RESULTS / "first-pass" / (kind + "-node.json"))
    require(
        previous["accepted"]
        and previous["original"] == record["signature"]
        and previous["total"] == previous["passed"] == 162
        and previous["order_checks"] == dict(passed=504, total=504),
        "Missing prior false pass",
    )
    new = read(RESULTS / (kind + "-node.json"))
    verdicts = {}
    edits = {**EDITS, "proposed": folder / "proposed.st"}
    for role, source in edits.items():
        v = read(RESULTS / (kind + "-" + role + ".json.gz"))
        require(
            v["requirements"] == EXPECTED
            and v["trace"] == screen["trace"]
            and v["grade_context"] == panel
            and v["original_sha256"] == digest(INPUT.read_bytes()) == screen["source_sha256"]
            and v["mapping_sha256"] == digest(canonical(read(WIRING))) == screen["mapping_sha256"]
            and v["candidate_sha256"] == digest(source.read_bytes()),
            "Unmatched program or trace",
        )
        require(
            v["same_motion_and_inputs"]
            and v["changed_outputs"] == 1
            and v["first_change_ms"] == record["signature"]["at"]
            and v["original_packets"]["transactions"]
            == v["edited_packets"]["transactions"]
            == 2 * v["recorded_inputs"]
            == 1768,
            "Changed motion, timing or exchange",
        )
        require(
            v["passed"] == len(v["tests"]) == 162
            and all(t["passed"] for t in v["tests"])
            and v["orders"]["total"] == v["orders"]["passed"] == len(v["orders"]["tests"]) == 504
            and all(t["passed"] for t in v["orders"]["tests"]),
            "Earlier panels did not pass",
        )
        crossed = read(folder / "crossed.json")
        require(
            crossed["complete"]
            and len(crossed["orders"]) == 31
            and crossed["checked"] == 132246
            and not crossed["first"],
            "Missing grade and return placements",
        )
        windows = read(folder / "windows.json")
        require(
            set(windows) == {"pause", "link"}
            and all(
                grid["passed"] == grid["total"] == 2133 and grid["kind"] == mode
                for mode, grid in windows.items()
            ),
            "Missing return placements",
        )
        g = v["grades"]
        failed = [r for r in g["tests"] if not r["passed"]]
        expected = 64 if kind == "pause" else 96
        require(
            g["total"] == len({canonical(t["job"]) for t in g["tests"]}) == len(g["tests"]) == expected
            and g["passed"] == g["total"] - len(failed)
            and v["accepted"] == (role != "narrow") == (not failed),
            "Inconsistent grade verdict",
        )
        if role == "narrow":
            require(
                len(failed) == 8
                and all(
                    t["job"]["lot"].endswith("RR") and t["rules"] == "A04" and t["motion"]
                    for t in failed
                )
                and failed[0]["job"]["lot"] == "GGGRR",
                "Counterexample disappeared",
            )
        if role == "proposed":
            require(read(folder / "verification.json") == g, "Proposal differs between compilers")
        else:
            portable = new["engineer" if role == "engineer" else "incomplete"]
            require(
                portable["first_failure"] == g["first"]
                and portable["accepted"] == v["accepted"]
                and portable["other_orders"]
                == (None if failed else dict(complete=True, checked=crossed["checked"]))
                and portable["grade_checks"] == dict(passed=g["passed"], total=g["total"])
                and portable["return_windows"]
                == (
                    None
                    if failed
                    else {
                        mode: {
                            key: grid[key]
                            for key in (
                                "passed",
                                "total",
                                "remaining_wrong",
                                "regressions",
                                "at_recorded_start",
                            )
                        }
                        for mode, grid in windows.items()
                    }
                ),
                "Portable verdict differs",
            )
        verdicts[role] = g["passed"]
    return dict(
        orders=screen["orders"],
        disturbances=screen["disturbances"],
        width=job["faults"][0]["span"],
        at=record["signature"]["at"],
        shorter=record["search"]["shorter"],
        matches=compact["matches"],
        passing=compact["passing"],
        pattern=compact["supports"][0],
        timing=162,
        standard_orders=504,
        crossed=expected,
        passed=verdicts,
    )


def summary():
    frozen = read(BASE / "freeze.json")
    for name, h in frozen["inputs"].items():
        file = (BASE / name).resolve()
        require(file.is_relative_to(BASE) and digest(file.read_bytes()) == h, "Changed initial trial")
    for station in ("Drawbridge", "FirstCycle"):
        values = read(RESULTS / (station + "-challenge.json"))
        raw = gzip.decompress((RESULTS / (station + ".jsonl.gz")).read_bytes())
        require(
            values["seed"] == frozen["seed"]
            and values["raw"] == digest(raw)
            and values["original"] == digest((BASE / station / (station + ".st")).read_bytes())
            and values["candidate"] == digest((BASE / station / "engineer.st").read_bytes())
            and values["original_failed"] == values["original_hidden"] == 32
            and values["total"] == values["passed"] == len(raw.splitlines()) == 352,
            "Different follow-up jobs",
        )
    initial = read(RESULTS / "first-pass/Drawbridge.json.gz")
    warm = read(RESULTS / "FirstCycle-startup.json.gz")
    probe = warm["inference"]
    require(
        initial["total"] == probe["total"] == 1152
        and probe["empty_scans"] == 1
        and initial["first_scans"] == probe["measured_images"] == 65536
        and warm["native"]["inputs"] == 200704
        and probe["declared_commands"] == dict(remaining=288, default_questions={"6": 288})
        and probe["default_questions"] == {"8": 1152}
        and probe["review"]["matches"] == 1
        and warm["optimum"] == mapping.minimum_questions(probe)
        and warm["optimum"]["worst_case"] == 8,
        "Unexpected startup assumptions",
    )
    old = read(RESULTS / "first-pass/pause-native.json.gz")
    require(
        old["accepted"]
        and old["candidate_sha256"] == digest(EDITS["narrow"].read_bytes())
        and old["passed"] == 162
        and old["orders"]["passed"] == 504
        and old["trace"] == read(RESULTS / "pause-screen.json")["trace"],
        "Missing native false pass",
    )
    return dict(
        revision_before_changes=frozen["revision"],
        seed=frozen["seed"],
        scope="Retrospective synthetic control. The two programs share sorting logic.",
        pause=issue("pause"),
        link=issue("link"),
    )


def replay_edit(kind, label, path):
    """Give each report the same fresh lwIP clock as its archived CLI run.

    Opening another connection inside one process retains timer phase.
    TCP acknowledgement counts can then differ even for identical Modbus
    streams. Preserve every field, including packet totals, for comparison.
    """
    with TemporaryDirectory(prefix="cellproof-verdict-") as work:
        out = Path(work) / "verdict.json"
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "checks.dropin",
                EVIDENCE / kind / "record.json",
                "--original",
                INPUT,
                "--fix",
                path,
                "--wire",
                "--out",
                out,
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        expected = read(RESULTS / (kind + "-" + label + ".json.gz"))
        if expected["accepted"]:
            expected["windows"] = read(EVIDENCE / kind / "windows.json")
            expected["crossed"] = read(EVIDENCE / kind / "crossed.json")
        require(
            result.returncode == int(not expected["accepted"]) and out.is_file(),
            f"{kind} {label} checker failed. {result.stderr[-500:]} {result.stdout[-300:]}",
        )
        verdict = read(out)
    changed = sorted(
        k
        for k in verdict.keys() | expected.keys()
        if k not in expected or k not in verdict or canonical(verdict[k]) != canonical(expected[k])
    )
    require(not changed, f"{kind} {label} changed fields {changed}")
    return verdict


def rerun():
    require(
        mapping.verify(INPUT, WIRING, 1) == read(RESULTS / "FirstCycle-startup.json.gz"),
        "Startup profile changed",
    )
    source = INPUT.read_bytes().decode()
    for kind in ("pause", "link"):
        folder = EVIDENCE / kind
        doc = read(folder / "record.json")
        screen = orders.verify(source, read(WIRING), read(folder / "order-search.json"), doc)
        require(screen == read(RESULTS / (kind + "-screen.json")), "Changed screen")
        for label, path in {**EDITS, "proposed": folder / "proposed.st"}.items():
            verdict = replay_edit(kind, label, path)
            print(kind, label, verdict["grades"]["passed"], "grade checks passed", flush=True)
    seed = read(BASE / "freeze.json")["seed"]
    with TemporaryDirectory() as work:
        for station in ("Drawbridge", "FirstCycle"):
            folder = BASE / station
            target = Path(work) / (station + ".jsonl.gz")
            result = reserve.evaluate(
                (folder / (station + ".st")).read_bytes().decode(),
                (folder / "engineer.st").read_bytes().decode(),
                read(folder / "map.json"),
                seed,
                target,
            )
            require(
                result == read(RESULTS / (station + "-challenge.json"))
                and gzip.decompress(target.read_bytes())
                == gzip.decompress((RESULTS / target.name).read_bytes()),
                "Different follow-up records",
            )
            print(station, "352 paired comparisons reproduced", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--rerun", action="store_true", help="Recompile trusted examples and replay all panels"
    )
    args = parser.parse_args()
    validated = summary()
    require(read(RESULTS / "summary.json") == validated, "Order summary changed")
    print(json.dumps(validated, indent=2), flush=True)
    if args.rerun:
        rerun()
