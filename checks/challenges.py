"""Reserved scenario families. The proposer never imports this module."""

from random import Random

from cellproof.cases import HELD, Case, Fault


def challenges(seed=517901, rounds=4):
    rng = Random(seed)
    yield "productive", Case(lot="RGRG")
    yield "all-good", Case(lot="GGG")
    yield "all-reject", Case(lot="RRR")
    yield "early", Case((Fault("pause", 0, 87),), lot="RG")
    yield "two-pauses", Case((Fault("pause", 393, 83), Fault("pause", 1094, 42)), lot="RGR")
    yield "perturbed", Case((Fault("pause", 1302, 99),), lot="RGR", mismatch=1)
    for r in range(rounds):
        for kind in HELD:
            low, high = {
                "bounce": (370, 1250),
                "reflection": (71, 130),
                "inertia": (210, 307),
                "wedge": (102, 235),
                "brownout": (333, 538),
                "lens": (190, 276),
                "reorder": (80, 190),
                "occlusion": (240, 320),
            }[kind]
            at = rng.randint(low, high)
            faults = (Fault(kind, at, rng.randint(125, 254)),)
            if r % 4 == 3:
                faults += (Fault("bounce", rng.randint(870, 1430), 66),)
            yield (
                f"{kind}-{r}",
                Case(
                    faults,
                    scan=rng.randint(5, 18),
                    bus=rng.randint(3, 15),
                    rx=rng.randint(0, 12),
                    tx=rng.randint(0, 10),
                    speed=rng.randint(780, 1220),
                    brake=rng.randint(6, 39),
                    dwell=rng.randint(26, 68),
                    cycle=rng.randint(320, 470),
                    mismatch=r % 2,
                    lot=rng.choice(["GGR", "RGR", "RGG", "GRRG"]),
                    offset=rng.randint(0, 5),
                ),
            )


def paired(seed=517901, rounds=4):
    """Use the identical lot, clocks and disturbance on both motion laws."""
    from dataclasses import replace

    for label, case in challenges(seed, rounds):
        for mode in (0, 1):
            yield f"{label}/{mode}", replace(case, mismatch=mode)
