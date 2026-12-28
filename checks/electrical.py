"""Compare ngspice measurements with independent first-order response equations."""

import argparse
import math
import os
import re
import subprocess
from pathlib import Path

from cellproof.cases import ROOT, Case, Fault
from cellproof.runtime import compile_st, digest, save, simulate

from .audit import inspect

CIRCUIT = ROOT / "models/electrical/signals.cir"


def reference():
    tau = 1320e-6
    ts = (1000 * 2000 / 3000) * 1e-6
    return dict(
        glitch_peak=3 * (1 - math.exp(-0.000201 / tau)),
        beam_rise=0.0200005 + tau * math.log(3),
        beam_fall=0.0600005 + tau * math.log(3),
        seat_rise=0.0210005 + ts * math.log(2.5),
        belt_90=0.0100005 + 0.005 * math.log(10),
        belt_10=0.0600015 + 0.005 * math.log(10 * (1 - math.exp(-10))),
        arm_90=0.0240005 + 0.002 * math.log(10),
        arm_10=0.0590015 + 0.002 * math.log(10 * (1 - math.exp(-17.5))),
        drive_current=5 / 24 * (1 - math.exp(-0.0449995 / 0.005)),
        arm_current=5 / 40 * (1 - math.exp(-0.0309995 / 0.002)),
    )


def evaluate(observed):
    rows = {}
    for key, expected in reference().items():
        tolerance = 0.002 if key == "glitch_peak" else 3e-6
        error = abs(observed[key] - expected)
        if error > tolerance:
            raise ValueError(f"{key} predicted {expected} but measured {observed[key]}")
        rows[key] = dict(
            predicted=expected,
            observed=observed[key],
            absolute_error=error,
            tolerance=tolerance,
            unit=("V" if key == "glitch_peak" else "A" if key.endswith("current") else "s"),
        )
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=ROOT / "out/electrical")
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    binary = os.environ.get("NGSPICE", "ngspice")
    data = subprocess.run(
        [binary, "-n", "-b", CIRCUIT],
        cwd=args.out,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=120,
    )
    (args.out / "run.log").write_text(data.stdout)
    if data.returncode:
        raise RuntimeError(data.stdout[:1000])
    observations = {
        k: float(v)
        for k, v in re.findall(r"(?im)^([a-z_0-9]+)\s*=\s*([-+0-9.e]+)", data.stdout)
        if k in reference()
    }
    print(observations)
    rows = evaluate(observations)
    save(
        args.out / "measurements.json",
        dict(circuit_sha256=digest(CIRCUIT.read_bytes()), measurements=rows),
    )
    # Treat the independently predicted decay to ten percent as one possible
    # coast parameter, never as an identified motor transfer function.
    case = Case(
        (Fault("pause", 1000, 65),), brake=math.ceil(1000 * (observations["belt_10"] - 0.0600015))
    )
    source = (ROOT / "evidence/incidents/restart/proposed.st").read_text()
    result = inspect(simulate(compile_st(source), case))
    if not result["passed"]:
        raise ValueError(result)
    save(args.out / "sensitivity.json", dict(scenario=case.to_dict(), audit=result))


if __name__ == "__main__":
    main()
