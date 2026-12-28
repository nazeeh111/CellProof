"""Export the common assembly, links and a recorded trajectory, in metres."""

import argparse
import csv
import json
from io import StringIO
from pathlib import Path
from xml.etree import ElementTree as E

from .design import BELT_Z, BINS, COLORS, HERE, STATION, TRAVEL, assembly

ASSETS = HERE / "robotics/assets"


def meters(v):
    return " ".join(f"{x / 1000:.7g}" for x in v)


def rgba(key):
    return " ".join(f"{int(COLORS[key][i : i + 2], 16) / 255:.5f}" for i in (1, 3, 5)) + " 1"


def dump(root):
    E.indent(root)
    return '<?xml version="1.0"?>\n' + E.tostring(root, encoding="unicode") + "\n"


def urdf():
    root = E.Element("robot", name="sorter")
    semantic = E.Element("robot", name="sorter")
    links = {name: E.SubElement(root, "link", name=name) for name in ["base", "slide", "tool"]}
    for p in assembly():
        for kind in ("visual", "collision"):
            element = E.SubElement(links[p.axis], kind, name=p.name)
            cylinder = p.shape == "y-cylinder"
            E.SubElement(
                element, "origin", xyz=meters(p.center), rpy="1.570796327 0 0" if cylinder else "0 0 0"
            )
            geom = E.SubElement(element, "geometry")
            if cylinder:
                E.SubElement(
                    geom, "cylinder", length=str(p.size[1] / 1000), radius=str(p.size[0] / 2000)
                )
            else:
                E.SubElement(geom, "box", size=meters(p.size))
            if kind == "visual":
                E.SubElement(
                    E.SubElement(element, "material", name=p.name + "_finish"),
                    "color",
                    rgba=rgba(p.color),
                )
    group = E.SubElement(semantic, "group", name="gantry")
    for name, parent, child, axis, lo, hi in [
        ("y_travel", "base", "slide", "0 1 0", -BINS / 1000, BINS / 1000),
        ("z_extension", "slide", "tool", "0 0 -1", 0, TRAVEL / 1000),
    ]:
        joint = E.SubElement(root, "joint", name=name, type="prismatic")
        E.SubElement(joint, "parent", link=parent)
        E.SubElement(joint, "child", link=child)
        E.SubElement(joint, "axis", xyz=axis)
        E.SubElement(joint, "limit", lower=str(lo), upper=str(hi), effort="5", velocity="3")
        E.SubElement(group, "joint", name=name)
        E.SubElement(semantic, "disable_collisions", link1=parent, link2=child, reason="Adjacent")
    return dump(root), dump(semantic)


def world():
    root = E.Element("sdf", version="1.10")
    w = E.SubElement(root, "world", name="inspection")
    for a, b in [
        ("physics", "Physics"),
        ("user-commands", "UserCommands"),
        ("scene-broadcaster", "SceneBroadcaster"),
    ]:
        E.SubElement(w, "plugin", filename=f"gz-sim-{a}-system", name=f"gz::sim::systems::{b}")
    light = E.SubElement(w, "light", type="directional", name="day")
    E.SubElement(light, "direction").text = "0.35 0.2 -0.9"
    E.SubElement(light, "diffuse").text = "0.92 0.92 0.92 1"
    for name in ("base", "slide", "tool", "carrier"):
        model = E.SubElement(w, "model", name=name)
        E.SubElement(model, "static").text = "true"
        link = E.SubElement(model, "link", name=name + "_link")
        if name == "carrier":
            E.SubElement(model, "pose").text = "0 0 0.067 0 0 0"
            v = E.SubElement(link, "visual", name="workpiece")
            E.SubElement(
                E.SubElement(E.SubElement(v, "geometry"), "box"), "size"
            ).text = "0.03 0.028 0.014"
            E.SubElement(E.SubElement(v, "material"), "diffuse").text = "0.95 0.68 0.18 1"
        for p in assembly():
            if p.axis != name:
                continue
            v = E.SubElement(link, "visual", name=p.name)
            rot = " 1.570796327 0 0" if p.shape == "y-cylinder" else " 0 0 0"
            E.SubElement(v, "pose").text = meters(p.center) + rot
            geom = E.SubElement(v, "geometry")
            if p.shape == "box":
                E.SubElement(E.SubElement(geom, "box"), "size").text = meters(p.size)
            else:
                shape = E.SubElement(geom, "cylinder")
                E.SubElement(shape, "length").text = str(p.size[1] / 1000)
                E.SubElement(shape, "radius").text = str(p.size[0] / 2000)
            mat = E.SubElement(v, "material")
            for k in ("ambient", "diffuse"):
                E.SubElement(mat, k).text = rgba(p.color)
    return dump(root)


def ease(t):
    u = max(0, min(1, t))
    return u * u * (3 - 2 * u)


def track(trace):
    # Visualization and collision-check path, interpolated from service progress.
    # It supplies no feedback to the commissioning benchmark.
    grip = {e[2]: (e[0], e[3]) for e in trace["events"] if e[1] == "grip"}
    for r in trace["rows"]:
        t, _, id_, x, _, motion, delivered = r[:7]
        p = motion / 1000
        at, reject = grip.get(id_, (10**9, 0))
        y = (-BINS if reject else BINS) * (ease((p - 0.24) / 0.30) - ease((p - 0.82) / 0.18))
        down = TRAVEL * (
            ease(p / 0.12) - ease((p - 0.12) / 0.12) + ease((p - 0.54) / 0.16) - ease((p - 0.70) / 0.12)
        )
        px, py, pz = x / 1000, 0, BELT_Z + 7
        if not id_:
            pz = -1000
        elif id_ <= delivered:
            px, py = STATION, (-BINS if reject else BINS)
        elif at <= t and p >= 0.12:
            px, py, pz = STATION, y, BELT_Z + 7 + TRAVEL - down
        yield (t, *[round(k / 1000, 9) for k in (y, down, px, py, pz)], id_, r[29], r[30])


def trajectory(trace):
    s = StringIO()
    writer = csv.writer(s, lineterminator="\n")
    writer.writerow(
        "ms y_travel z_extension carrier_x carrier_y carrier_z id credited_good credited_reject".split()
    )
    writer.writerows(track(trace))
    return s.getvalue()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--trace", type=Path, default=HERE.parent / "evidence/incidents/restart/repaired.json"
    )
    parser.add_argument("--out", type=Path, default=ASSETS)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    robot, srdf = urdf()
    for name, body in [
        ("sorter.urdf", robot),
        ("sorter.srdf", srdf),
        ("cell.sdf", world()),
        ("trajectory.csv", trajectory(json.loads(args.trace.read_text()))),
    ]:
        (args.out / name).write_text(body)


if __name__ == "__main__":
    main()
