"""Fast discovery monitor. Acceptance uses a separate event and scan audit."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Finding:
    code: str
    ms: int
    detail: str

    def to_dict(self):
        return vars(self)


def screen(trace):
    first = []
    for e in trace.events:
        if e.code in (6, 7, 8, 9):
            first.append(
                Finding(
                    ("empty", "coast", "uninspected", "route")[e.code - 6],
                    e.ms,
                    f"Part {e.id}, observed value {e.value}",
                )
            )
    for row in trace.rows:
        y = row.y
        if y[5] > row.good or y[6] > row.scrap:
            first.append(
                Finding(
                    "overcount",
                    row.ms,
                    f"PLC {y[5]} good / {y[6]} reject, deposited {row.good} good / {row.scrap} reject",
                )
            )
            break
        if (not row.x[0] or not row.x[1]) and (y[0] or y[1] or y[2]):
            first.append(
                Finding("inhibit", row.ms, f"Output while permit={row.x[0]}, frame age={row.age} ms")
            )
            break
    if first:
        return min(first, key=lambda f: f.ms)
    last = trace.rows[-1]
    if last.deposited != len(trace.case.lot) or last.part:
        return Finding(
            "stall", last.ms, f"{last.deposited}/{len(trace.case.lot)} deposited, phase {last.y[8]}"
        )
    if last.y[5:7] != [trace.case.lot.count("G"), trace.case.lot.count("R")]:
        return Finding("tally", last.ms, "Counts did not reconcile with the bill of work")
    return None


def completion(trace):
    return (
        max((e.ms for e in trace.events if e.code == 5), default=0) if not trace.rows[-1].part else None
    )
