"""Conservative box-envelope test of the recorded nonadjacent robot links."""

import json
import math
from itertools import pairwise
from xml.etree import ElementTree as ET

from cellproof.cases import ROOT
from cellproof.runtime import save
from models.robot import ASSETS, track


def bound(p):
    center = [float(x) * 1000 for x in p.find("origin").get("xyz").split()]
    box = p.find("geometry/box")
    if box is not None:
        dimensions = [float(x) * 1000 for x in box.get("size").split()]
    else:
        roll = p.find("geometry/cylinder")
        diam = 2000 * float(roll.get("radius"))
        dimensions = [diam, 1000 * float(roll.get("length")), diam]
    return [(a - b / 2, a + b / 2) for a, b in zip(center, dimensions, strict=True)]


def swept(box, first, second):
    offsets = [(0, 0), (1000 * first[1], 1000 * second[1]), (-1000 * first[2], -1000 * second[2])]
    return [(lo + min(y), hi + max(y)) for (lo, hi), y in zip(box, offsets, strict=True)]


def separation(a, b):
    return math.sqrt(sum(max(i[0] - j[1], j[0] - i[1], 0) ** 2 for i, j in zip(a, b, strict=True)))


def verify():
    robot = ET.parse(ASSETS / "sorter.urdf")

    def shapes(group):
        return [(p.get("name"), bound(p)) for p in robot.findall(f".//link[@name='{group}']/collision")]

    fixed, tool = shapes("base"), shapes("tool")
    frames = list(track(json.loads((ROOT / "evidence/incidents/restart/repaired.json").read_text())))
    count = 0
    best = (float("inf"),)
    rejected = False
    # Deliberately insert a block through the pickup volume as a negative control.
    obstruction = [(232, 248), (-10, 10), (72, 85)]
    for a, b in pairwise(frames):
        for label, box in tool:
            hull = swept(box, a, b)
            rejected |= separation(hull, obstruction) == 0
            for name, base in fixed:
                count += 1
                best = min(best, (separation(hull, base), a[0], label, name))
    if not rejected or not count or best[0] <= 0:
        raise ValueError("Missing geometry, contact or insensitive clearance check")
    return dict(
        pairs_checked=count,
        intervals=len(frames) - 1,
        min_envelope_gap_mm=round(best[0], 6),
        interval_start_ms=best[1],
        tool=best[2],
        base=best[3],
        inserted_obstruction_detected=rejected,
    )


if __name__ == "__main__":
    result = verify()
    save(ROOT / "out/clearance.json", result)
    print(result)
