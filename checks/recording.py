"""Read the archived ROS 2 record without the simulator, exporter or ROS libraries.

A deliberately narrow reader for this uncompressed, little-endian fixture.
It inspects the MCAP data section only. Use a full MCAP reader for the index,
schema definitions, compression, or any other recording.
"""

import json
import math
import struct
import zlib
from hashlib import sha256
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "models/robotics/assets"
BAG = ROOT / "evidence/ros2/recorded.mcap"
MAGIC = b"\x89MCAP0\r\n"
EPOCH = 1_000_000_000
TICK = 10_000_000
JOINT = "recorded_joint_states"
TF = "recorded_transforms"
CHANNELS = {
    JOINT: "sensor_msgs/msg/JointState",
    TF: "tf2_msgs/msg/TFMessage",
    "receipt": "std_msgs/msg/Int32",
    **{
        f"{k}_{q}": "std_msgs/msg/Int32"
        for k in ("physical", "original", "edited")
        for q in ("good", "reject")
    },
}


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def records(data):
    pos = 0
    while pos < len(data):
        need(len(data) - pos >= 9, "Truncated record header")
        op, length = struct.unpack_from("<BQ", data, pos)
        pos += 9
        need(pos + length <= len(data), "Truncated record body")
        yield op, data[pos : pos + length]
        pos += length


class Cursor:
    def __init__(self, data, *, cdr=False):
        if cdr:
            need(data[:4] == b"\x00\x01\x00\x00", "Expected little-endian CDR")
            data = data[4:]
        self.pos = 0
        self.data = data
        self.cdr = cdr

    def take(self, n):
        i = self.pos
        self.pos += n
        need(self.pos <= len(self.data), "Truncated field")
        return self.data[i : self.pos]

    def number(self, code="I"):
        width = struct.calcsize("<" + code)
        if self.cdr:
            self.take((-self.pos) % width)
        return struct.unpack("<" + code, self.take(width))[0]

    def string(self):
        s = self.take(self.number())
        if self.cdr:
            need(s.endswith(b"\0"), "Unterminated CDR string")
            s = s[:-1]
        return s.decode("utf-8")

    def header(self, stamp):
        sec, ns = self.number("i"), self.number()
        need(0 <= ns < EPOCH and sec * EPOCH + ns == stamp, "Observation time mismatch")
        return self.string()

    def end(self):
        need(self.pos == len(self.data), "Trailing payload")


def decode(topic, payload, stamp):
    r = Cursor(payload, cdr=True)
    if topic == JOINT:
        need(r.header(stamp) == "base" and r.number() == 2, "Joint frame")
        names = [r.string(), r.string()]
        need(r.number() == 2 and len(set(names)) == 2, "Joint dimensions")
        value = dict(zip(names, [r.number("d"), r.number("d")], strict=True))
        need(r.number() == 0 and r.number() == 0, "Unexpected joint derivatives")
    elif topic == TF:
        need(r.number() == 3, "Missing transform")
        value = {}
        for _ in range(3):
            pair = r.header(stamp), r.string()
            need(pair not in value, "Duplicate transform")
            value[pair] = tuple(r.number("d") for _ in range(3))
            need(tuple(r.number("d") for _ in range(4)) == (0, 0, 0, 1), "Unexpected rotation")
    else:
        value = r.number("i")
    r.end()
    return value


def read(data):
    need(data.startswith(MAGIC) and data.endswith(MAGIC), "MCAP magic")
    stream = records(data[8:-8])
    op, header = next(stream)
    need(op == 1 and Cursor(header).string() == "ros2", "ROS 2 profile")
    frames = {}
    channels = {}
    types = {}
    ended = False
    for op, chunk in stream:
        if op == 15:
            ended = True
            break
        if op == 7:
            continue
        need(op == 6, "Expected a chunk")
        r = Cursor(chunk)
        begin, end, size, crc = r.number("Q"), r.number("Q"), r.number("Q"), r.number()
        need(r.string() == "" and r.number("Q") == size, "Expected uncompressed chunk")
        body = r.take(size)
        r.end()
        need(zlib.crc32(body) == crc, "Chunk CRC")
        for kind, b in records(body):
            sub = Cursor(b)
            uid = sub.number("H")
            if kind == 3:
                name = sub.string()
                need(sub.string() == "ros2msg" and uid not in types, "Unexpected schema")
                types[uid] = name
            elif kind == 4:
                schema = sub.number("H")
                key = sub.string()
                label = key.removeprefix("/cellproof/")
                need(
                    key == "/cellproof/" + label
                    and label in CHANNELS
                    and types.get(schema) == CHANNELS[label]
                    and sub.string() == "cdr"
                    and uid not in channels
                    and label not in channels.values(),
                    "Wrong topic or encoding",
                )
                channels[uid] = label
            else:
                need(kind == 5 and uid in channels, "Unexpected channel")
                label = channels[uid]
                seq, ns, pub = sub.number(), sub.number("Q"), sub.number("Q")
                need(begin <= ns <= end and ns == pub == EPOCH + TICK * seq, "Sequence or time")
                frame = frames.setdefault(seq, {})
                need(label not in frame, "Duplicate channel at scan")
                frame[label] = decode(label, b[sub.pos :], ns)
    need(ended and set(frames) == set(range(496)), "Incomplete recording")
    need(all(f.keys() == CHANNELS.keys() for f in frames.values()), "Missing topic")
    return [frames[i] for i in range(len(frames))]


def read_models():
    robot = ET.parse(MODELS / "sorter.urdf")
    semantics = ET.parse(MODELS / "sorter.srdf")
    world = ET.parse(MODELS / "cell.sdf")
    joints = {}
    for j in robot.findall("joint"):
        need(j.get("type") == "prismatic" and j.find("origin") is None, "Expected translation at origin")
        axis = tuple(map(float, j.find("axis").get("xyz").split()))
        pair = j.find("parent").get("link"), j.find("child").get("link")
        limits = j.find("limit")
        joints[j.get("name")] = (
            pair,
            axis,
            *[float(limits.get(k)) for k in ("lower", "upper", "velocity")],
        )
    need(
        {j.get("name") for j in semantics.findall("group[@name='gantry']/joint")} == joints.keys(),
        "MoveIt group and URDF differ",
    )
    need(
        {m.get("name") for m in world.findall("world/model")} == {"base", "slide", "tool", "carrier"},
        "Gazebo display frames differ",
    )

    def xyz(element):
        return tuple(float(x) for x in element.text.split()[:3])

    half = xyz(world.find(".//visual[@name='workpiece']/geometry/box/size"))[2] / 2
    bins = []
    for disposition in ("good", "reject"):
        floor = world.find(f".//visual[@name='{disposition}_floor']")
        x, y, z = xyz(floor.find("pose"))
        bins.append((x, y, z + xyz(floor.find("geometry/box/size"))[2] / 2 + half))
    return joints, bins


def evaluate(frames):
    """Recover deposition class and counting divergence from recorded observations."""
    joints, bins = read_models()
    peaks = {joint: 0.0 for joint in joints}
    previous = {joint: 0.0 for joint in joints}
    deposits = []
    amounts = [[0, 0]]
    extra = []
    seen = 0
    old = [0, 0]
    for i, f in enumerate(frames):
        ms = i * TICK // 1_000_000
        need(f[JOINT].keys() == joints.keys(), "Joint names")
        for name, (pair, axis, lo, hi, speed) in joints.items():
            pos = f[JOINT][name]
            need(lo <= pos <= hi, "Joint displacement")
            peaks[name] = max(peaks[name], abs(pos - previous[name]) * EPOCH / TICK)
            need(peaks[name] <= speed, "Sampled joint speed")
            need(f[TF].get(pair) == tuple(pos * d for d in axis), "Signed frame displacement")
        previous = f[JOINT]
        carrier = f[TF].get(("base", "carrier"))
        need(carrier is not None and all(map(math.isfinite, carrier)), "Invalid carrier")

        def counts(stem):
            return [f[stem + "_good"], f[stem + "_reject"]]

        physical = counts("physical")
        if physical != amounts[-1]:
            step = [n - a for a, n in zip(amounts[-1], physical, strict=True)]
            need(step in ([1, 0], [0, 1]), "Physical sequence")
            slot = step.index(1)
            need(math.dist(carrier, bins[slot]) < 1e-8, "Carrier missed the recorded bin")
            deposits.append(dict(first_sample_ms=ms, bin="reject" if slot else "good"))
            amounts.append(physical)
        receipt = f["receipt"]
        need(seen <= receipt <= seen + 1 and receipt < len(amounts), "Invalid receipt")
        need(counts("edited") == amounts[receipt], "Edited receipt mismatch")
        now = counts("original")
        if now != old and receipt == seen:
            extra.append(dict(scan_ms=ms, receipt=receipt, physical=physical, credited=now))
        seen, old = receipt, now
    need(seen == len(deposits) == 3 and amounts[-1] == [2, 1], "Incomplete production")
    return dict(
        scans=len(frames),
        messages=len(frames) * len(CHANNELS),
        deposits=deposits,
        peak_sampled_m_s={k: round(v, 9) for k, v in peaks.items()},
        original_updates_without_new_receipt=extra,
        original_counts=old,
        edited_counts=counts("edited"),
        physical_counts=amounts[-1],
    )


def inspect(path=BAG):
    raw = path.read_bytes()
    report = evaluate(read(raw))
    need(
        report["original_updates_without_new_receipt"]
        == [dict(scan_ms=1070, receipt=1, physical=[1, 0], credited=[2, 0])]
        and report["original_counts"] == [3, 1],
        "Archived duplicate absent or different",
    )
    return dict(sha256=sha256(raw).hexdigest(), **report)


if __name__ == "__main__":
    result = inspect()
    output = ROOT / "out/ros2/reconciliation.json"
    output.parent.mkdir(exist_ok=True, parents=True)
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(result)
