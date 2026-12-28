"""Continuous velocity envelope for the display path in models.robot.

All displacements are in millimetres and cycle times in milliseconds.
The numerical value of one millimetre per ms is one metre per second.
The interpolation pauses when the service clock pauses. Acceleration and
the stepwise rounding of the displayed position are separate issues.
"""

from fractions import Fraction
from math import ceil
from xml.etree import ElementTree as Xml

from .design import BINS, TRAVEL
from .robot import ASSETS

# Fractions of the active robot service interval. A smoothstep has maximum
# slope 3/2 halfway through a stroke. All segments on an axis are disjoint.
STROKES = {
    "y_travel": [(24, 54, BINS), (82, 100, -BINS)],
    "z_extension": [(0, 12, TRAVEL), (12, 24, -TRAVEL), (54, 70, TRAVEL), (70, 82, -TRAVEL)],
}


def specification(urdf=ASSETS / "sorter.urdf"):
    tree = Xml.parse(urdf)
    axes = {}
    for name, segments in STROKES.items():
        limits = tree.find(f"joint[@name='{name}']/limit")
        if limits is None:
            raise ValueError("Missing robot axis " + name)
        lo, hi, v = [Fraction(limits.get(attr)) for attr in ("lower", "upper", "velocity")]
        expected = (-BINS, BINS) if name == "y_travel" else (0, TRAVEL)
        if (lo * 1000, hi * 1000) != expected or v <= 0:
            raise ValueError("Recheck robot dimensions and limits")
        scale = max(Fraction(150 * abs(d), b - a) for a, b, d in segments)
        axes[name] = dict(peak_mm=float(scale), limit_m_s=float(v), min_ms=ceil(scale / v))
    return axes


def service_ms(case, ticket):
    if type(ticket) is not int or not 1 <= ticket <= len(case.lot):
        raise ValueError("Ticket outside order")
    return case.cycle + (23 * (1 + ticket % 3) if case.mismatch else 0)


def envelope(case, axes=None):
    """Evaluate all requested transfers, even if a controller fails to start."""
    axes = axes or specification()
    durations = [service_ms(case, i + 1) for i in range(len(case.lot))]
    minimum = max(v["min_ms"] for v in axes.values())
    return dict(
        durations_ms=durations,
        minimum_setting_ms=minimum - min(durations) + case.cycle,
        over_limit=[i for i, t in enumerate(durations, 1) if t < minimum],
        peak_m_s={k: round(v["peak_mm"] / min(durations), 9) for k, v in axes.items()},
    )
