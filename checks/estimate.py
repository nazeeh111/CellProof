"""Rebuild the paired tables from observations with SQLite and no simulation imports."""

import argparse
import csv
import json
import random
import sqlite3
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIELDS = (
    "id profile project policy target baseline_failures onset_ms edited_onset_ms "
    "original_failures edited_failures target_signature source_signature unchanged_history supported"
).split()
PROJECTS = ("restart", "beam", "brake", "jam", "servo", "vision", "network")
TARGETS = ("retuned", "alternate", "startup")


def require(test, why):
    if not test:
        raise ValueError(why)


def data(c, path):
    c.execute("CREATE TABLE observations (" + ",".join(FIELDS) + ", PRIMARY KEY(id,policy,target))")
    with path.open() as f:
        c.executemany(
            "INSERT INTO observations VALUES (" + ",".join(["?"] * len(FIELDS)) + ")",
            ([r[k] for k in FIELDS] for r in csv.DictReader(f)),
        )
    # Recompute the score without consulting the support flag or reason.
    c.executescript("""
        CREATE VIEW verdicts AS
        SELECT *,
          baseline_failures='' AND onset_ms<>'' AND edited_onset_ms=onset_ms AND
          original_failures<>'' AND edited_failures='' AND
          source_signature<>'' AND source_signature=target_signature AND
          (project<>'restart' OR unchanged_history='1') AS passes
        FROM observations;
        CREATE VIEW paired AS
        SELECT id, profile, project, target, baseline_failures,
            SUM(passes*(policy='clock')) AS clock,
            SUM(passes*(policy='ticket')) AS ticket,
            SUM(passes*(policy='milestone')) AS milestone
        FROM verdicts GROUP BY id,profile,project,target,baseline_failures
        HAVING COUNT(DISTINCT policy)=3;
    """)
    n, bad = c.execute("""
        SELECT COUNT(*), SUM(supported <> CAST(passes AS TEXT) OR
            policy NOT IN ('clock','ticket','milestone')) FROM verdicts
    """).fetchone()
    require((n, bad) == (7560, 0), "Unknown rule, incorrect score or incomplete study")
    valid = c.execute("""
        SELECT COUNT(*) FROM (SELECT id FROM paired GROUP BY id
            HAVING COUNT(DISTINCT target)=3 AND COUNT(DISTINCT profile)=1
                AND COUNT(DISTINCT project)=1)
    """).fetchone()[0]
    require(valid == 840, "Missing paired cases")


def totals(c, reference):
    keys = ("n", "clock", "ticket", "milestone", "both", "neither", "gains", "losses")
    for target in TARGETS:
        group = reference["targets"][target]
        for project in ("*", *PROJECTS):
            row = c.execute(
                """
                SELECT COUNT(*),SUM(clock),SUM(ticket),SUM(milestone),
                    SUM(clock AND milestone),SUM(NOT clock AND NOT milestone),
                    SUM(milestone AND NOT clock),SUM(clock AND NOT milestone),
                    SUM(baseline_failures<>'')
                FROM paired WHERE target=? AND (project=? OR ?='*')
            """,
                (target, project, project),
            ).fetchone()
            ref = group["total"] if project == "*" else group["by_project"][project]
            require(row[:-1] == tuple(ref[k] for k in keys), f"Counts changed for {target}/{project}")
            if project == "*":
                require(row[0] == 840 and row[-1] == group["reasons"]["clock"]["baseline"], "Controls")


def ratio(groups):
    return sum(d for d, _ in groups) / sum(n for _, n in groups)


def check(base):
    report = json.loads((base / "summary.json").read_text())
    with closing(sqlite3.connect(":memory:")) as c:
        data(c, base / "audit.csv")
        totals(c, report)
        profiles = dict(
            (p, (d, n))
            for p, d, n in c.execute("""
            SELECT profile, SUM(milestone-clock), COUNT(*)
            FROM paired WHERE target='retuned' GROUP BY profile ORDER BY profile
        """)
        )
    require(list(map(int, profiles)) == list(range(1200, 1224)), "Unexpected profiles")
    groups = list(profiles.values())
    rng = random.Random(904213)
    draws = sorted(ratio([groups[int(24 * rng.random())] for _ in range(24)]) for _ in range(10000))
    estimates = dict(
        fraction=ratio(groups),
        low=draws[249],
        high=draws[9749],
        equal_profiles=sum(d / n for d, n in groups) / 24,
    )
    for key, value in estimates.items():
        require(abs(report["primary"][key] - value) < 1e-14, "Different estimate for " + key)
    omitted = {p: ratio(groups[:i] + groups[i + 1 :]) for i, p in enumerate(profiles)}
    return dict(estimates=estimates, omit_one_profile=omitted)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source", type=Path, default=ROOT / "results/retime")
    out = check(cli.parse_args().source)
    print(json.dumps(out, indent=2))
