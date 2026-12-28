"""Parametric commissioning geometry. Millimetres in the conveyor frame.

The infeed is at x=0. The locating stop registers a 30 mm carrier at x=240.
Joint zero is the raised tool above the nest. No part is a manufacturing drawing.
"""

import csv
import json
from dataclasses import asdict, dataclass
from math import cos, pi, sin
from pathlib import Path

HERE = Path(__file__).resolve().parent
MECH = HERE / "mechanical"
STATION = 240
BINS = 108
TRAVEL = 36
BELT_Z = 60
RAIL_Z = 166
COLORS = {
    "frame": "#bad0d5",
    "edge": "#52737d",
    "dark": "#233f4b",
    "roller": "#87a4ad",
    "rail": "#dbe8ec",
    "drive": "#177385",
    "belt": "#435864",
    "aluminium": "#dae2e6",
    "focus": "#e6ac51",
    "glass": "#205565",
    "good": "#15796c",
    "reject": "#bf633e",
    "light": "#f4f8f9",
    "rubber": "#31464d",
}


@dataclass(frozen=True)
class Solid:
    name: str
    center: tuple
    size: tuple
    color: str
    axis: str = "base"
    shape: str = "box"


def assembly():
    out = []

    def add(name, center, size, color, axis="base", shape="box"):
        out.append(Solid(name, center, size, color, axis, shape))

    def shaft(name, x, y, z, length, r, color):
        add(name, (x, y, z), (2 * r, length, 2 * r), color, shape="y-cylinder")

    # Extruded side plates, rollers and belt. Support pads are individual solids.
    middle = STATION / 2
    for yy, side in [(-42, "near"), (42, "far")]:
        add(side + "_side", (middle, yy, 45), (STATION + 66, 6, 26), "frame")
        add(
            side + "_inlay", (middle, yy + (-3.3 if yy < 0 else 3.3), 45), (STATION + 55, 0.6, 5), "edge"
        )
        for i, x in enumerate((0, STATION)):
            add(f"{side}_foot_{i}", (x, yy, 2), (28, 15, 4), "rubber")
            add(f"{side}_leg_{i}", (x, yy, 18), (18, 10, 28), "rail")
    for name, x in [("tail", -16), ("head", STATION + 16)]:
        shaft(name + "_pulley", x, 0, 45, 78, 12, "roller")
        for sign in (-1, 1):
            shaft(f"{name}_axle_{sign}", x, sign * 47, 45, 4, 6, "edge")
    add("top_belt", (middle, 0, 58.5), (STATION + 34, 76, 3), "belt")
    add("return_belt", (middle, 0, 31.5), (STATION + 34, 76, 3), "belt")
    for sign in (-1, 1):
        add(f"guide_{sign}", (middle, sign * 32, 63), (STATION + 40, 3, 6), "rail")
    add("drive_housing", (-16, -68, 45), (34, 38, 36), "drive")
    add("drive_end", (-16, -89, 45), (29, 4, 31), "dark")
    for i in range(5):
        add(f"cooling_rib_{i}", (-16, -54 - i * 6, 64), (26, 2, 2), "frame")
    add("positive_stop", (STATION + 17, 0, 65), (4, 42, 10), "focus")
    for sign in (-1, 1):
        add(f"eye_{sign}", (STATION - 4, sign * 42, 67), (13, 8, 18), "dark")
        add(f"eye_lens_{sign}", (STATION - 4, sign * 37, 68), (7, 2, 7), "focus")
    add("nest_switch", (STATION + 23, 0, 63), (8, 14, 10), "drive")
    # Oblique inspection head supported from the far side.
    add("camera_mast", (STATION - 56, 42, 87), (10, 8, 58), "edge")
    add("camera_bar", (STATION - 56, 22, 119), (10, 48, 6), "rail")
    add("vision_body", (STATION - 48, 4, 105), (24, 18, 22), "drive")
    add("vision_optic", (STATION - 33, 4, 100), (6, 12, 12), "glass")
    # Output trays have an open top and simple clearance walls.
    for sign, key in ((1, "good"), (-1, "reject")):
        y = sign * BINS
        add(key + "_plinth", (STATION, y, 26), (61, 62, 52), "frame")
        add(key + "_floor", (STATION, y, 56), (74, 74, 8), "rail")
        for s in (-1, 1):
            add(f"{key}_side_{s}", (STATION + s * 35, y, 69), (4, 74, 18), "edge")
            add(f"{key}_rim_{s}", (STATION, y + s * 35, 69), (66, 4, 18), key)
        add(key + "_tag", (STATION - 31, y, 37), (1, 46, 11), key)
    # Bridge sits behind the tool along x. Slide and ram are separate joint groups.
    for side in (-1, 1):
        y = side * (BINS + 57)
        add(f"bridge_pad_{side}", (STATION + 38, y, 4), (44, 33, 8), "edge")
        add(f"bridge_post_{side}", (STATION + 38, y, (RAIL_Z - 6) / 2), (20, 20, RAIL_Z - 22), "rail")
        add(f"post_track_{side}", (STATION + 27.5, y, 79), (1, 7, 141), "edge")
    add("bridge", (STATION + 38, 0, RAIL_Z), (25, 2 * (BINS + 75), 28), "frame")
    for z in (RAIL_Z - 7, RAIL_Z + 7):
        add("cross_rail_" + str(z), (STATION + 23, 0, z), (5, 2 * (BINS + 70), 5), "edge")
    add("cross_drive", (STATION + 38, BINS + 83, RAIL_Z), (29, 16, 32), "drive")
    add("y_saddle", (STATION + 16, 0, RAIL_Z), (9, 46, 34), "drive", "slide")
    add("lift_body", (STATION, 0, RAIL_Z), (22, 28, 46), "dark", "slide")
    add("lift_cap", (STATION, 0, RAIL_Z + 26), (22, 28, 6), "drive", "slide")
    add("z_spindle", (STATION, 0, 155), (10, 12, 64), "roller", "tool")
    add("wrist", (STATION, 0, 118), (28, 26, 10), "drive", "tool")
    add("pickup_pad", (STATION, 0, 111.5), (20, 20, 3), "rubber", "tool")
    return out


def faces(s):
    """Closed, outward-oriented convex shell per solid including roller ends."""
    x, y, z = s.center
    a, b, c = (v / 2 for v in s.size)
    if s.shape == "box":
        section = [(-a, -c), (a, -c), (a, c), (-a, c)]
    else:
        section = [(a * cos(2 * pi * i / 32), c * sin(2 * pi * i / 32)) for i in range(32)]
    n = len(section)
    vs = [(x + u, y + d, z + w) for d in (-b, b) for u, w in section]
    fs = [list(range(n)), list(reversed(range(n, n * 2)))]
    for i in range(n):
        k = (i + 1) % n
        fs.append([i, n + i, n + k, k])
    return vs, fs


def scad(solids):
    lines = [
        "// Y and Z offsets in mm. Regenerate from models/design.py to change dimensions.",
        f"gantry_y = 0; // [-{BINS}:{BINS}]",
        f"extension = 0; // [0:{TRAVEL}]",
        "show_carrier = true;",
        "carrier_x = 116; // [0:240]",
        "$fn=48;",
        "module cell() {",
    ]
    for s in solids:
        x, y, z = s.center
        offset = " + gantry_y" if s.axis != "base" else ""
        drop = " - extension" if s.axis == "tool" else ""
        lines.append(f"  // {s.name}")
        c = f'  color("{COLORS[s.color]}") translate([{x},{y}{offset},{z}{drop}]) '
        if s.shape == "box":
            c += f"cube({list(s.size)},center=true);"
        else:
            c += f"rotate([90,0,0]) cylinder(d={s.size[0]},h={s.size[1]},center=true);"
        lines.append(c)
    lines.extend(
        [
            "}",
            "cell();",
            'if(show_carrier) color("#dd923f") translate([carrier_x,0,67]) cube([30,28,14],center=true);',
        ]
    )
    return "\n".join(lines) + "\n"


def step(solids):
    # A closed planar B-rep, one named solid per piece. Face loops share
    # vertex references. Rollers use 32-sided sections in this exchange view.
    data = []

    def add(s):
        data.append(f"#{len(data) + 1}={s};")
        return "#" + str(len(data))

    def array(seq):
        return "(" + ",".join(seq) + ")"

    ctx = add(
        "APPLICATION_CONTEXT('configuration controlled 3d designs of mechanical parts and assemblies')"
    )
    add(f"APPLICATION_PROTOCOL_DEFINITION('international standard','config_control_design',1994,{ctx})")
    mech = add(f"MECHANICAL_CONTEXT('',{ctx},'mechanical')")
    product = add(f"PRODUCT('sorter','Indexing cell','Virtual model',({mech}))")
    form = add(f"PRODUCT_DEFINITION_FORMATION_WITH_SPECIFIED_SOURCE('1','',{product},.NOT_KNOWN.)")
    frame = add(f"DESIGN_CONTEXT('',{ctx},'design')")
    definition = add(f"PRODUCT_DEFINITION('design','',{form},{frame})")
    ds = add(f"PRODUCT_DEFINITION_SHAPE('','',{definition})")
    mm = add("(LENGTH_UNIT()NAMED_UNIT(*)SI_UNIT(.MILLI.,.METRE.))")
    rad = add("(NAMED_UNIT(*)PLANE_ANGLE_UNIT()SI_UNIT($,.RADIAN.))")
    sr = add("(NAMED_UNIT(*)SI_UNIT($,.STERADIAN.)SOLID_ANGLE_UNIT())")
    eps = add(f"UNCERTAINTY_MEASURE_WITH_UNIT(LENGTH_MEASURE(1.E-6),{mm},'distance_accuracy_value','')")
    geom = add(
        f"(GEOMETRIC_REPRESENTATION_CONTEXT(3)GLOBAL_UNCERTAINTY_ASSIGNED_CONTEXT(({eps}))GLOBAL_UNIT_ASSIGNED_CONTEXT(({mm},{rad},{sr}))REPRESENTATION_CONTEXT('','3D'))"
    )

    def unit(u):
        norm = sum(x * x for x in u) ** 0.5
        return tuple(x / norm for x in u)

    def direction(v):
        return add("DIRECTION(''," + array(f"{x:.12f}" for x in unit(v)) + ")")

    def delta(u, v):
        return [a - b for a, b in zip(u, v)]

    def point(v):
        return add("CARTESIAN_POINT(''," + array(f"{x:.9f}" for x in v) + ")")

    def axes(origin, axis, ref_dir):
        return add(f"AXIS2_PLACEMENT_3D('',{origin},{direction(axis)},{direction(ref_dir)})")

    parts = [axes(point((0, 0, 0)), (0, 0, 1), (1, 0, 0))]
    for s in solids:
        vs, fs = faces(s)
        points = [point(v) for v in vs]
        vertices = [add(f"VERTEX_POINT('',{v})") for v in points]
        edges = {}
        sides = []
        for loop in fs:
            oriented = []
            for i, j in zip(loop, loop[1:] + [loop[0]]):
                key = tuple(sorted((i, j)))
                if key not in edges:
                    u, v = key
                    d = direction(delta(vs[v], vs[u]))
                    vec = add(f"VECTOR('',{d},1.)")
                    line = add(f"LINE('',{points[u]},{vec})")
                    edges[key] = add(f"EDGE_CURVE('',{vertices[u]},{vertices[v]},{line},.T.)")
                sense = ".T." if i < j else ".F."
                oriented.append(add(f"ORIENTED_EDGE('',*,*,{edges[key]},{sense})"))
            u, v, w = loop[:3]
            x = delta(vs[v], vs[u])
            y = delta(vs[w], vs[u])
            z = [x[i] * y[j] - x[j] * y[i] for i, j in ((1, 2), (2, 0), (0, 1))]
            place = axes(points[u], z, x)
            plane = add(f"PLANE('',{place})")
            poly = add("EDGE_LOOP(''," + array(oriented) + ")")
            rim = add(f"FACE_OUTER_BOUND('',{poly},.T.)")
            sides.append(add(f"ADVANCED_FACE('',({rim}),{plane},.T.)"))
        shell = add("CLOSED_SHELL(''," + array(sides) + ")")
        parts.append(add(f"MANIFOLD_SOLID_BREP('{s.name}',{shell})"))
    shape = add("ADVANCED_BREP_SHAPE_REPRESENTATION('Indexing cell'," + array(parts) + "," + geom + ")")
    add(f"SHAPE_DEFINITION_REPRESENTATION({ds},{shape})")
    header = """ISO-10303-21;
HEADER;
FILE_DESCRIPTION(('Simulated commissioning geometry, millimetres'),'2;1');
FILE_NAME('sorter.step','2026-12-27T00:00:00',('Contributors'),(''),'Python','Geometry exporter','');
FILE_SCHEMA(('CONFIG_CONTROL_DESIGN'));
ENDSEC;
DATA;
"""
    return header + "\n".join(data) + "\nENDSEC;\nEND-ISO-10303-21;\n"


def generate():
    solids = assembly()
    (MECH / "sorter.scad").write_text(scad(solids))
    (MECH / "sorter.step").write_text(step(solids))
    with (MECH / "parts.csv").open("w", newline="") as stream:
        w = csv.writer(stream, lineterminator="\n")
        w.writerow("name group primitive x_mm y_mm z_mm dx_mm dy_mm dz_mm finish".split())
        for s in solids:
            w.writerow([s.name, s.axis, s.shape, *s.center, *s.size, s.color])
    obj = dict(
        parts=[asdict(s) for s in solids],
        colors=COLORS,
        station=STATION,
        belt=BELT_Z,
        bins=BINS,
        stroke=TRAVEL,
    )
    (HERE.parent / "studio/assembly.js").write_text(
        "// Generated by python3 -m models.design\nglobalThis.Assembly="
        + json.dumps(obj, separators=(",", ":"))
        + ";\n"
    )
    print(len(solids), "editable components")


if __name__ == "__main__":
    generate()
