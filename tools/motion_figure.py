"""Render the analytic return velocity and scan differences directly as SVG."""

import json
from math import floor
from xml.sax.saxutils import escape

from cellproof.cases import ROOT
from checks.motion_samples import horizontal
from checks.verify import require

BLUE = "#135b70"
ORANGE = "#ba4b20"
GRAY = "#536770"
INK = "#162f38"


def graphic():
    sample = json.loads((ROOT / "evidence/motion-sampling.json").read_text())
    panels = [
        ("A peak between scans", sample["between_scans"]),
        (
            "A peak introduced by rounding",
            next(z for z in sample["boundary"] if z["scan"] == 4 and z["speed"] == 1000),
        ),
    ]
    data = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1160" height="454" viewBox="0 0 1160 454" role="img" aria-labelledby="title description">',
        '<title id="title">Slide speed inferred from scans compared with the continuous return stroke</title>',
        '<desc id="description">With a 25 millisecond scan a 3.75 metre per second peak looks like 2.695. With a 4 millisecond scan the reported positions imply 3.125 when the profile peaks at 3.</desc>',
        '<rect width="1160" height="454" rx="14" fill="#f5f9fa"/>',
        '<g font-family="Helvetica,Arial,sans-serif">',
    ]

    def label(x, y, text, size=15, color=INK, weight=400, anchor="start"):
        data.append(
            f'<text x="{x:.2f}" y="{y:.2f}" fill="{color}" text-anchor="{anchor}" font-weight="{weight}" font-size="{size}">{escape(str(text))}</text>'
        )

    def line(x, y, x2, y2, color, width=1, dash=""):
        extra = f' stroke-dasharray="{dash}"' if dash else ""
        data.append(
            f'<path d="M{x:.2f} {y:.2f}L{x2:.2f} {y2:.2f}" fill="none" stroke="{color}" stroke-width="{width}"{extra}/>'
        )

    for left, color, title, dash in [
        (37, BLUE, "Continuous return", ""),
        (298, ORANGE, "Speed from recorded positions", ""),
        (650, GRAY, "URDF limit of 3 m/s", "6 5"),
    ]:
        line(left, 34, left + 35, 34, color, 3, dash)
        label(left + 48, 39, title, 16)
    line(580, 76, 580, 418, "#d2e0e5")
    for i, (title, r) in enumerate(panels):
        x0 = 72 + 570 * i
        w = 478
        duration, scan, grip = r["cycle"], r["scan"], r["first_grip"]
        low, high, step = (180, 260, 20) if i == 0 else (235, 315, 20)

        def X(t):
            return x0 + (t - low) * w / (high - low)

        def Y(v):
            return 334 - 41.5 * v

        label(x0 - 34, 93, title, 22, INK, 700)
        label(x0 - 34, 119, f"{scan} ms scan  /  {duration} ms service  /  speed in m/s", 15, GRAY)
        for y in range(5):
            line(
                x0,
                Y(y),
                x0 + w,
                Y(y),
                GRAY if y == 3 else "#d6e4e8",
                1.3 if y == 3 else 1,
                "6 5" if y == 3 else "",
            )
            label(x0 - 15, Y(y) + 5, y, 14, GRAY, 400, "end")
        for stamp in range(low, high + 1, step):
            label(X(stamp), 357, stamp, 14, GRAY, 400, "middle")
        label(x0 + w / 2, 381, "Time since pickup (ms)", 14, GRAY, 400, "middle")
        curve = []
        for j in range(641):
            t = low + (high - low) * j / 640
            u = (t - 0.82 * duration) / (0.18 * duration)
            v = max(0, 6 * u * (1 - u) * 108 / (0.18 * duration))
            curve.append(f"{X(t):.2f},{Y(v):.2f}")
        data.append(
            f'<polyline points="{" ".join(curve)}" fill="none" stroke="{BLUE}" stroke-width="3.6"/>'
        )
        begin = floor((grip + low) / scan) * scan - grip
        high_read = 0
        last = None
        for t in range(begin, high, scan):

            def position(ms):
                p = max(0, min(1000, (ms * 1000) // duration))
                return round(float(horizontal(p, 1000)), 6)

            val = abs(position(t) - position(t + scan)) / scan
            high_read = max(high_read, val)
            line(X(max(low, t)), Y(val), X(min(high, t + scan)), Y(val), ORANGE, 3.0)
            if last is not None:
                line(X(t), Y(last), X(t), Y(val), ORANGE, 1.5)
            last = val
        require(abs(high_read - r["csv_peak"]) < 1e-6, "Chart and measured peak differ")
        label(x0, 421, f"Profile peak   {r['continuous_peak']:.3f}", 17, BLUE, 700)
        label(x0 + w, 421, f"Scan estimate   {r['csv_peak']:.3f}", 17, ORANGE, 700, "end")
    return "\n".join([*data, "</g>", "</svg>", ""])


if __name__ == "__main__":
    (ROOT / "docs/return-speed.svg").write_text(graphic())
