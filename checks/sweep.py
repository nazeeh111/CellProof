"""Independently certify an offline order and timing search on trusted local ST.

The Studio reports its own simulation count. Reconstruct all work orders,
raw placements and the first qualifying hit without the Studio grouping.
"""

import argparse
from dataclasses import asdict, replace
from pathlib import Path

from cellproof.adapter import compile_mapped
from cellproof.cases import ROOT, Case, Fault
from cellproof.runtime import canonical, digest, save, simulate
from checks.audit import EXPECTED, inspect
from checks.dropin import failure, read
from checks.grade_return import run
from checks.grades import words
from checks.order_results import read as load
from checks.verify import require
from checks.window import limits, placements


def first(program, c, control, ticket, kind):
    """Reject all earlier hits with a batch check. Classify any competing failure in Python."""
    seed = replace(c, faults=(Fault(kind, 0, 1),))
    b = limits(seed, control, ticket)
    checked, issue = run(program, program, seed, control, ticket, b, kind)
    found = None
    if issue:
        f = issue["job"]["faults"][0]
        job = replace(c, faults=(Fault(**f),))
        match = failure(control, simulate(program, job))
        if match and match["ticket"] == ticket:
            found = dict(ticket=ticket, lot=c.lot, **f)
        else:
            # The smoke test detected something besides the selected
            # identity error. Do not silently skip the rest of this row.
            for checked, f in enumerate(sorted(placements(b), key=lambda x: (x.span, x.at)), 1):
                trace = simulate(program, replace(c, faults=(f,)))
                match = failure(control, trace)
                if match and match["ticket"] == ticket:
                    found = dict(ticket=ticket, lot=c.lot, **asdict(f))
                    break
    return dict(**b, lot=c.lot, placements=checked), found


def verify(source, mapping, log, record=None):
    require(log.get("format") == "cellproof.windows.v1", "Not a return-window log")
    kind, all_lots = log["kind"], log["all"]
    require(
        type(all_lots) is bool and kind in ("either", "pause", "link"), "Unexpected search parameters"
    )
    cfg = log["job"]
    require(
        set(cfg) == set(Case().to_dict()) - ({"lot"} if all_lots else set()) and cfg["faults"] == [],
        "Unexpected job schema",
    )
    lots = [s for n in range(2, 7) for s in words(n)] if all_lots else [cfg["lot"]]
    program = compile_mapped(source, mapping, cfg["scan"])
    modes = ("pause", "link") if kind == "either" else (kind,)
    controls = []
    windows = []
    sims = 0
    hit = None
    for scope in ["last", "earlier"] if all_lots else ["each"]:
        for lot in lots:
            c = Case.from_dict(dict(cfg, lot=lot))
            control = simulate(program, c)
            sims += 1
            healthy = inspect(control)["passed"]
            if scope != "earlier":
                controls.append(dict(lot=lot, healthy=healthy))
            if not healthy:
                continue
            tickets = range(len(lot) - (scope == "earlier"), len(lot) - 1 if scope == "last" else 0, -1)
            for t in tickets:
                for mode in modes:
                    row, hit = first(program, c, control, t, mode)
                    windows.append(row)
                    if hit:
                        break
                if hit:
                    break
            if hit:
                break
        if hit:
            break
    require(controls == log["orders"] and log.get("hit") == hit, "Different controls or first hit")
    require(len(windows) == len(log["windows"]), "Missing return windows")
    for actual, supplied in zip(windows, log["windows"], strict=True):
        stripped = dict(supplied)
        trials = stripped.pop("simulations")
        require(
            stripped == actual and type(trials) is int and 0 < trials <= actual["placements"],
            "Different placement counts",
        )
        sims += trials
    total = sum(x["placements"] for x in windows)
    require(log["simulations"] == sims and log["placements"] == total, "Invalid search counts")
    if record is not None:
        require(
            hit and record["source"] == source and record["mapping"] == mapping, "Different controller"
        )
        fault = {k: hit[k] for k in ("kind", "at", "span")}
        require(
            record["request"]["seed"] == fault
            and record["signature"]["ticket"] == hit["ticket"]
            and Case.from_dict(record["initial"])
            == Case.from_dict(dict(cfg, lot=hit["lot"], faults=[fault])),
            "Different selected placement",
        )
    return dict(
        orders=len(controls),
        healthy=sum(r["healthy"] for r in controls),
        windows=len(windows),
        placements=total,
        first=hit,
        requirements=EXPECTED,
        source_sha256=digest(source),
        mapping_sha256=digest(canonical(mapping)),
        log_sha256=digest(canonical(log)),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("mapping", type=Path)
    parser.add_argument("log", type=Path)
    parser.add_argument("--record", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "out/return-search.json")
    args = parser.parse_args()
    result = verify(
        args.source.read_bytes().decode(),
        load(args.mapping),
        load(args.log),
        read(args.record) if args.record else None,
    )
    save(args.out, result)
    print(result, flush=True)
