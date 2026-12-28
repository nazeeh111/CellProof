"""Count the native plant calls made by each stage of the two pulse grids."""

import argparse
from collections import Counter
from pathlib import Path

from cellproof.cases import ROOT
from cellproof.runtime import save, simulate
from checks.archive import compare
from checks.pulses import verify
from checks.verify import require
from experiments.pulses import run


def measured(stage, counts):
    def execute(program, case):
        trace = simulate(program, case)
        counts[stage] += 1
        return trace

    return execute


def check(out):
    counts = Counter()
    run(out, execute=measured("enumeration", counts))
    compare("pulses", out)
    result = verify(
        out,
        build=measured("checker_setup", counts),
        execute=measured("grid", counts),
        negative=measured("control", counts),
    )
    save(out / "verified.json", result)
    compare("pulses", out, exhaustive=True)
    require(
        counts["checker_setup"]
        == counts["enumeration"]
        == 2 * sum(result[k]["classes"] for k in ("photoeye", "communication")),
        "Unexpected representative cost",
    )
    require(
        counts["grid"] == sum(result[k]["matching"] for k in ("photoeye", "communication")),
        "Grid cost mismatch",
    )
    require(counts["control"] == len(result["direct_permit_control"]["starts_ms"]), "Missing control")
    return dict(
        calls=dict(counts),
        checker=sum(counts.values()) - counts["enumeration"],
        total=sum(counts.values()),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "out/pulses")
    args = parser.parse_args()
    require(args.out.resolve() != (ROOT / "results/pulses").resolve(), "Use a new output directory")
    report = check(args.out)
    save(args.out / "cost.json", report)
    print("Closed-loop calls", report)
