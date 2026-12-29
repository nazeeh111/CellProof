"""Build real closed-loop examples supporting the memory bounds and their limits."""

import argparse
from pathlib import Path

from cellproof.cases import ROOT, Case, Fault
from cellproof.reboot import probes, replay
from cellproof.retention import BASE
from cellproof.runtime import compile_st, simulate
from checks.audit import EXPECTED, inspect
from checks.verify import require


def distinguish():
    # Construct a common visible ticket 6. The permit is absent on the
    # recovery scan. It may or may not have been present one scan earlier.
    histories = []
    for previous in (5, 6):
        for rejects in range(previous + 1):
            lot = "R" * rejects + "G" * (6 - rejects)
            pause = 3900 if previous == 6 else 3890
            job = Case((Fault("pause", pause, 3901 - pause),), lot=lot)
            ref = simulate(compile_st(BASE.read_text()), job)
            require(inspect(ref)["passed"], "Six-ticket control failed")
            at = 390
            scan = ref.rows[at]
            require(
                scan.x[13] == 6
                and scan.x[0] == 0
                and scan.y[5:8] == [previous - rejects, rejects, previous],
                "No distinct ledger",
            )
            item = dict(
                lot=lot, pause_ms=pause, inputs=scan.x[:], required=scan.y[5:8], before=ref.fingerprint()
            )
            for codec in ("number", "tray"):
                t, tokens = replay(job, codec, [3900])
                require(
                    bytes(ref.rows) == bytes(t.rows) and bytes(ref.events) == bytes(t.events),
                    "Restart changed behavior",
                )
                item[codec] = tokens[at - 1]
            histories.append(item)
    require(len({tuple(d["required"]) for d in histories}) == 13, "Repeated ledger")
    require(
        len({tuple(d["inputs"][:11] + d["inputs"][12:]) for d in histories}) == 1,
        "Other signals changed",
    )
    require(len({d["number"] for d in histories}) == 13, "ID decoder collision")
    same = [d for d in histories if not d["inputs"][11]]
    require(
        len(same) == len({d["tray"] for d in same}) == 12
        and len({tuple(d["inputs"]) for d in same}) == 1,
        "Different visible image",
    )
    return histories


def ambiguity():
    pair = []
    prefix = None
    for at, span in ((580, 1), (570, 11)):
        job = Case((Fault("pause", at, span),), lot="G")
        correct, tokens = replay(job, "tray", [580])
        late, old = replay(job, "late", [580])
        require(inspect(correct)["passed"], "On-time checkpoint failed")
        before = [r.record() for r in correct.rows[:57]]
        require(prefix is None or before == prefix, "Unequal histories through last durable scan")
        prefix = before
        require(
            [r.x[:] for r in late.rows] == [r.x[:] for r in correct.rows]
            and bytes(late.events) == bytes(correct.events),
            "Different physical behavior",
        )
        pair.append(
            dict(
                case=job.to_dict(),
                image=late.rows[58].x[:],
                last_durable_ms=560,
                available_word=old[56],
                on_time_word=tokens[57],
                required=correct.rows[58].y[5:8],
                returned=late.rows[58].y[5:8],
                late=inspect(late),
                fingerprints=[late.fingerprint(), correct.fingerprint()],
            )
        )
    a, b = pair
    require(
        a["image"] == b["image"]
        and a["available_word"] == b["available_word"]
        and a["required"] != b["required"]
        and a["returned"] == b["returned"]
        and not a["late"]["passed"]
        and b["late"]["passed"],
        "Missing ambiguity",
    )
    return pair


def clocks():
    # Post hoc challenge. Put the cut on the scan after the first new
    # booking, or a neighboring scan. Move the one-ms interruption over the
    # same three places. Generate anchors before either intervention.
    for law in (0, 1):
        for period in range(4, 26):
            for lot in ("G", "R"):
                base = Case(lot=lot, mismatch=law, scan=period)
                m = compile_st(BASE.read_text())
                plain = simulate(m, base)
                require(inspect(plain)["passed"], "Invalid clock control")
                start = next(r.ms for r in plain.rows if r.y[7])
                for pause in range(3):
                    from dataclasses import replace

                    case = replace(base, faults=(Fault("pause", start + period * pause, 1),))
                    t = simulate(m, case)
                    require(inspect(t)["passed"], "Invalid pause control")
                    masks, _ = probes(t, "late")
                    for offset in range(3):
                        cut = start + period * offset
                        first, second = (replay(case, d, [cut])[0] for d in ("late", "tray"))
                        error = inspect(first)
                        require(
                            inspect(second)["passed"]
                            and bytes(second.rows) == bytes(t.rows)
                            and bytes(second.events) == bytes(t.events),
                            "Intact marker failed at an adjacent cut",
                        )
                        require(
                            bool(masks[cut // period] & 1) == (not error["passed"]),
                            "Probe prediction differs",
                        )
                        if not error["passed"]:
                            require(
                                set(error["failures"]) == {"A04"}
                                and first.rows[-1].y[5:8] == second.rows[-1].y[5:8],
                                "Expected hidden discrepancy",
                            )
                        yield dict(
                            lot=lot,
                            alternate=law,
                            period=period,
                            first_booking_ms=start,
                            pause_offset=pause,
                            restart_offset=offset,
                            cut_ms=cut,
                            late_pass=int(error["passed"]),
                            intact_pass=1,
                            late_home_ms=error["home_ms"],
                            limit_ms=error["limit_ms"],
                        )


def run(dest):
    import csv

    from cellproof.runtime import save

    rows = list(clocks())
    grid = [
        [
            sum(1 - r["late_pass"] for r in rows if r["pause_offset"] == i and r["restart_offset"] == j)
            for j in range(3)
        ]
        for i in range(3)
    ]
    report = dict(
        requirements=EXPECTED,
        ledger_witnesses=distinguish(),
        late_witnesses=ambiguity(),
        neighborhood=len(rows),
        late_failures=grid,
        same_totals_on_failures=sum(map(sum, grid)),
        intact=sum(r["intact_pass"] for r in rows),
    )
    dest.mkdir(parents=True, exist_ok=True)
    with (dest / "neighbors.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    save(dest / "limits.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "out/restart-limits")
    r = run(parser.parse_args().out)
    print(len(r["ledger_witnesses"]), "distinct prefixes, two equal-image late histories")
    print(r["neighborhood"], "paired jobs. Late failures by pause and restart", r["late_failures"])
