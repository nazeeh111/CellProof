"""Write ROS 2 CDR sensor observations in MCAP, then reopen and check payloads.

Requires mcap and mcap-ros2-support. The file is data only. No ROS graph,
device, executor or environment-specific time source is used.
"""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from struct import unpack_from

from mcap.reader import make_reader
from mcap.writer import CompressionType
from mcap_ros2.decoder import DecoderFactory
from mcap_ros2.writer import Writer

from cellproof.cases import ROOT
from cellproof.runtime import digest, save

from .robot import ASSETS

HEADER = """std_msgs/Header header"""
NESTED = """================================================================================
MSG: std_msgs/Header
builtin_interfaces/Time stamp
string frame_id
================================================================================
MSG: builtin_interfaces/Time
int32 sec
uint32 nanosec
"""
JOINT = (
    HEADER
    + """
string[] name
float64[] position
float64[] velocity
float64[] effort
"""
    + NESTED
)
TF = (
    """geometry_msgs/TransformStamped[] transforms
================================================================================
MSG: geometry_msgs/TransformStamped
std_msgs/Header header
string child_frame_id
geometry_msgs/Transform transform
================================================================================
MSG: geometry_msgs/Transform
geometry_msgs/Vector3 translation
geometry_msgs/Quaternion rotation
================================================================================
MSG: geometry_msgs/Vector3
float64 x
float64 y
float64 z
================================================================================
MSG: geometry_msgs/Quaternion
float64 x
float64 y
float64 z
float64 w
"""
    + NESTED
)
T0 = 1000000000
LABELS = [
    "physical_good",
    "physical_reject",
    "original_good",
    "original_reject",
    "edited_good",
    "edited_reject",
    "receipt",
]
PREFIX = "/cellproof/"
NAMES = ["y_travel", "z_extension"]


def source():
    with (ASSETS / "trajectory.csv").open() as f:
        track = list(csv.DictReader(f))
    folder = ROOT / "evidence/incidents/restart"
    old, edited = [
        json.loads((folder / (name + ".json")).read_text())["rows"] for name in ["original", "repaired"]
    ]
    records = []
    for row, a, b in zip(track, old, edited, strict=True):
        if int(row["ms"]) != a[0] or a[:24] != b[:24]:
            raise ValueError("The two traces cannot share a kinematic recording")
        x = [float(row[v]) for v in NAMES + ["carrier_x", "carrier_y", "carrier_z"]]
        records.append((T0 + a[0] * 1000000, x, [a[7], a[8], a[29], a[30], b[29], b[30], a[23]]))
    return records


def produce(path, records):
    with path.open("wb") as stream:
        writer = Writer(stream, compression=CompressionType.NONE)
        joints = writer.register_msgdef("sensor_msgs/msg/JointState", JOINT)
        tf = writer.register_msgdef("tf2_msgs/msg/TFMessage", TF)
        scalar = writer.register_msgdef("std_msgs/msg/Int32", "int32 data\n")
        for i, (ns, pose, counts) in enumerate(records):

            def emit(topic, schema, body):
                writer.write_message(
                    PREFIX + topic, schema, body, log_time=ns, publish_time=ns, sequence=i
                )

            stamp = dict(sec=ns // T0, nanosec=ns % T0)
            emit(
                "recorded_joint_states",
                joints,
                dict(
                    header=dict(stamp=stamp, frame_id="base"),
                    name=NAMES,
                    position=pose[:2],
                    velocity=[],
                    effort=[],
                ),
            )

            def transform(parent, child, x, y, z):
                return dict(
                    header=dict(stamp=stamp, frame_id=parent),
                    child_frame_id=child,
                    transform=dict(
                        translation=dict(x=x, y=y, z=z), rotation=dict(x=0.0, y=0.0, z=0.0, w=1.0)
                    ),
                )

            frames = [
                transform("base", "slide", 0.0, pose[0], 0.0),
                transform("slide", "tool", 0.0, 0.0, -pose[1]),
                transform("base", "carrier", *pose[2:]),
            ]
            emit("recorded_transforms", tf, dict(transforms=frames))
            for channel, value in zip(LABELS, counts, strict=True):
                emit(channel, scalar, dict(data=value))
        writer.finish()


def check(value, why):
    if not value:
        raise ValueError(why)


def read_joint(raw):
    """Second decoder for this specific little-endian JointState layout."""
    check(raw[:4] == b"\x00\x01\x00\x00", "Expected CDR little-endian encapsulation")
    data = raw[4:]
    pos = 0

    def number(fmt, width=4):
        nonlocal pos
        pos = (pos + width - 1) // width * width
        n = unpack_from("<" + fmt, data, pos)[0]
        pos += width
        return n

    def string():
        nonlocal pos
        length = number("I")
        field = data[pos : pos + length]
        pos += length
        check(field[-1:] == b"\0", "CDR string terminator")
        return field[:-1].decode()

    ns = number("i") * T0 + number("I")
    check(string() == "base", "Joint frame")
    names = [string() for _ in range(number("I"))]
    positions = [number("d", 8) for _ in range(number("I"))]
    check(number("I") == 0 and number("I") == 0 and pos == len(data), "Unexpected velocity or effort")
    return ns, names, positions


def audit(path, records):
    totals = Counter()
    with path.open("rb") as stream:
        reader = make_reader(stream, validate_crcs=True, decoder_factories=[DecoderFactory()])
        check(reader.get_header().profile == "ros2", "MCAP profile")
        for schema, ch, msg, value in reader.iter_decoded_messages():
            label = ch.topic.removeprefix(PREFIX)
            i = totals[label]
            ns, pose, counts = records[i]
            check(
                ch.topic == PREFIX + label
                and msg.sequence == i
                and msg.log_time == msg.publish_time == ns,
                "Ordering",
            )
            check(ch.message_encoding == "cdr" and schema.encoding == "ros2msg", "Encoding")
            if label == "recorded_joint_states":
                check(schema.name == "sensor_msgs/msg/JointState", "Joint type")
                check(read_joint(msg.data) == (ns, NAMES, pose[:2]), "Independent CDR comparison")
                check(value.name == NAMES and list(value.position) == pose[:2], "Joint state")
            elif label == "recorded_transforms":
                check(len(value.transforms) == 3, "Frame count")
                for t, expected in zip(
                    value.transforms,
                    [
                        ("base", "slide", 0, pose[0], 0),
                        ("slide", "tool", 0, 0, -pose[1]),
                        ("base", "carrier", *pose[2:]),
                    ],
                    strict=True,
                ):
                    v = t.transform.translation
                    check(
                        (t.header.frame_id, t.child_frame_id, v.x, v.y, v.z) == expected,
                        "Transform mismatch",
                    )
                    check(t.header.stamp.sec * T0 + t.header.stamp.nanosec == ns, "Stamp")
                    q = t.transform.rotation
                    check((q.x, q.y, q.z, q.w) == (0, 0, 0, 1), "Rotation")
            else:
                check(label in LABELS and value.data == counts[LABELS.index(label)], "Ledger signal")
                check(unpack_from("<i", msg.data, 4)[0] == value.data, "Int32 payload")
            totals[label] += 1
    check(len(totals) == len(LABELS) + 2 and set(totals.values()) == {len(records)}, "Missing samples")
    return dict(
        profile="ros2",
        encoding="cdr",
        messages=sum(totals.values()),
        per_topic=dict(totals),
        origin_ns=T0,
        final_ns=records[-1][0],
        sha256=digest(path.read_bytes()),
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=ROOT / "out/ros2")
    a = cli.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    path = a.out / "recorded.mcap"
    frames = source()
    produce(path, frames)
    report = audit(path, frames)
    save(a.out / "recorded.json", report)
    print(report)
