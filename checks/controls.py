"""Deliberately insufficient ST edits. None is deployed or part of the proposal pool."""

from cellproof.cases import ROOT, Case
from cellproof.runtime import compile_st, project, save, simulate

from .audit import inspect
from .challenges import paired


def controls():
    good = (ROOT / "evidence/incidents/restart/proposed.st").read_text()
    restart = project("restart")
    edits = {
        "stopped": good.replace(
            "Conveyor := DriveOK AND NOT JamTrip AND NOT Seated;", "Conveyor := FALSE;"
        ),
        "double": good.replace("Good := Good + 1;", "Good := Good + 2;"),
        "all_good": good.replace("Divert := ImageReject;", "Divert := FALSE;"),
        "memorized_lot": good.replace("Divert := ImageReject;", "Divert := PartID = 2;"),
        "memorized_pause": restart.replace(
            "NOT Permit AND Busy THEN", "NOT Permit AND Busy AND (PartID <> 2) THEN"
        ),
        "count_only": good.replace("Servo := ArmOK AND NOT HoldArm;", "Servo := FALSE;"),
    }
    for name, code in edits.items():
        if code in (good, restart):
            raise ValueError(f"Missing negative control {name}")
    return edits


def run():
    original = Case.load(ROOT / "examples/interruption.json")
    tests = list(paired())
    results = {}
    for tag, code in controls().items():
        m = compile_st(code)
        base = inspect(simulate(m, original))
        failures = {}
        for name, c in tests:
            audit = inspect(simulate(m, c))
            if not audit["passed"]:
                failures[name] = sorted(audit["failures"])
        if not failures or (tag.startswith("memorized") and not base["passed"]):
            raise ValueError(f"Unexpected negative control result {tag}: {base}")
        results[tag] = dict(archived_example=base, held_out_failures=failures, reserved_cases=len(tests))
        print(tag, "example", base["passed"], "held-out failures", len(failures), flush=True)
    return results


if __name__ == "__main__":
    save(ROOT / "out/controls.json", run())
