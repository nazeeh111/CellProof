"""Independent ROS 2 subscriber and rosbag2 / tf2 recording check in the isolated image."""

import argparse
import csv
import hashlib
import json
import math
import time
from collections import Counter
from pathlib import Path

import rclpy
import rosbag2_py
from rclpy.serialization import deserialize_message
from rclpy.time import Time
from rosidl_runtime_py.utilities import get_message
from sensor_msgs.msg import JointState
from tf2_ros import Buffer

PREFIX = "/cellproof/"
JOINT = PREFIX + "recorded_joint_states"
TF = PREFIX + "recorded_transforms"
SCALARS = [
    "physical_good",
    "physical_reject",
    "original_good",
    "original_reject",
    "edited_good",
    "edited_reject",
    "receipt",
]


def require(condition, msg):
    if not condition:
        raise RuntimeError(msg)


def close(actual, target):
    require(
        len(actual) == len(target)
        and all(
            math.isclose(a, b, abs_tol=1e-8, rel_tol=0) for a, b in zip(actual, target, strict=True)
        ),
        "Signed position mismatch",
    )


def joint(msg, when, frame):
    require(
        msg.header.frame_id == "base" and Time.from_msg(msg.header.stamp).nanoseconds == when,
        "Incorrect joint time or frame",
    )
    require(
        list(msg.name) == ["y_travel", "z_extension"] and not msg.velocity and not msg.effort,
        "Joint topic layout",
    )
    close(list(msg.position), [frame["y_travel"], frame["z_extension"]])


def observe(frames, dest):
    # Subscribe before launching the replay. Use one host-local domain in
    # an empty network namespace. No topic used here accepts control input.
    node = rclpy.create_node("cellproof_recorded_echo")
    arrival = []
    listener = node.create_subscription(JointState, JOINT, arrival.append, 1024)
    (dest / "ready").write_text("observer ready\n")
    until = time.monotonic() + 120
    while len(arrival) < len(frames) and time.monotonic() < until:
        rclpy.spin_once(node, timeout_sec=0.1)
    require(len(arrival) == len(frames), "Incomplete ROS joint delivery, received " + str(len(arrival)))
    with (dest / "received.csv").open("w", newline="") as out:
        rows = csv.writer(out, lineterminator="\n")
        rows.writerow(["recorded_ns", "y_travel", "z_extension"])
        for msg, frame in zip(arrival, frames, strict=True):
            t = 10**9 + int(frame["ms"]) * 10**6
            joint(msg, t, frame)
            rows.writerow([t, *msg.position])
    node.destroy_subscription(listener)
    node.destroy_node()
    print("Observed", len(arrival), "time-aligned ROS joint states", flush=True)


def shift(tf):
    v = tf.transform.translation
    q = tf.transform.rotation
    close([q.x, q.y, q.z, q.w], [0, 0, 0, 1])
    return [v.x, v.y, v.z]


def archive(path, frames):
    rosbag = rosbag2_py.SequentialReader()
    rosbag.open(
        rosbag2_py.StorageOptions(uri=str(path), storage_id="mcap"),
        rosbag2_py.ConverterOptions("cdr", "cdr"),
    )
    types = {r.name: get_message(r.type) for r in rosbag.get_all_topics_and_types()}
    require(set(types) == {JOINT, TF, *[PREFIX + v for v in SCALARS]}, "Unexpected topics")
    by_time = {}
    totals = Counter()
    while rosbag.has_next():
        topic, data, stamp = rosbag.read_next()
        msg = deserialize_message(data, types[topic])
        group = by_time.setdefault(stamp, {})
        require(topic not in group, "Repeated topic at this instant")
        group[topic] = msg
        totals[topic] += 1
    require(
        len(by_time) == len(frames) and all(totals[k] == len(frames) for k in types),
        "Missing registered data",
    )
    buffer = Buffer()
    discrepancy = None
    for frame in frames:
        ms = int(frame["ms"])
        when = 10**9 + ms * 10**6
        row = by_time[when]
        joint(row[JOINT], when, frame)
        ensure = set()
        for transform in row[TF].transforms:
            require(Time.from_msg(transform.header.stamp).nanoseconds == when, "Wrong transform time")
            ensure.add((transform.header.frame_id, transform.child_frame_id))
            buffer.set_transform(transform, "recorded_cell")
        require(
            ensure == {("base", "slide"), ("slide", "tool"), ("base", "carrier")}
            and len(row[TF].transforms) == 3,
            "Unexpected TF tree",
        )
        point = Time.from_msg(row[JOINT].header.stamp)
        close(
            shift(buffer.lookup_transform("base", "tool", point)),
            [0, frame["y_travel"], -frame["z_extension"]],
        )
        close(
            shift(buffer.lookup_transform("tool", "base", point)),
            [0, -frame["y_travel"], frame["z_extension"]],
        )
        close(
            shift(buffer.lookup_transform("base", "carrier", point)),
            [frame[k] for k in ("carrier_x", "carrier_y", "carrier_z")],
        )
        g, r, og, orr, eg, er, ticket = [row[PREFIX + key].data for key in SCALARS]
        require(
            [eg, er] == [frame["credited_good"], frame["credited_reject"]], "Different edited counts"
        )
        require(eg <= g and er <= r and ticket <= g + r, "Inconsistent count timeline")
        if discrepancy is None and (og > g or orr > r):
            discrepancy = ms
    require(
        (discrepancy, g, r, og, orr, eg, er) == (1070, 2, 1, 3, 1, 2, 1),
        "Restart evidence was not reproduced",
    )
    return dict(
        messages=sum(totals.values()),
        channels=dict(totals),
        tf_lookups=3 * len(frames),
        first_excess_ms=discrepancy,
        physical=[g, r],
        original=[og, orr],
        edited=[eg, er],
    )


def verify(frames, dest, bag):
    data = archive(bag, frames)
    with (dest / "scene.csv").open() as stream:
        poses = list(csv.DictReader(stream))
    with (dest / "received.csv").open() as stream:
        ros = list(csv.DictReader(stream))
    with (dest / "moveit.csv").open() as stream:
        plan = list(csv.DictReader(stream))
    prior = -1
    for frame, pose, observation, state in zip(frames, poses, ros, plan, strict=True):
        require(
            int(state["ms"]) == frame["ms"] and state["bounds"] == "1" and state["collision"] == "0",
            "Planning scene readback mismatch",
        )
        close([float(state["tool_" + a]) for a in "xyz"], [0, frame["y_travel"], -frame["z_extension"]])
        t = int(pose["gazebo_ns"])
        require(
            t > prior
            and int(pose["ms"]) == frame["ms"]
            and int(observation["recorded_ns"]) == 10**9 + int(frame["ms"]) * 10**6,
            "Missing or out-of-order observation",
        )
        prior = t
        y, z = frame["y_travel"], frame["z_extension"]
        close([float(observation[k]) for k in ("y_travel", "z_extension")], [y, z])
        close(
            [float(pose[f"{name}_{axis}"]) for name in ("slide", "tool", "carrier") for axis in "xyz"],
            [0, y, 0, 0, y, -z, frame["carrier_x"], frame["carrier_y"], frame["carrier_z"]],
        )
    require(len(frames) == 496 and len(poses) == len(ros) == len(frames), "Truncated scene")
    data.update(
        moveit_states=len(plan),
        scene_frames=len(poses),
        pose_checks=3 * len(poses),
        ros_received=len(ros),
        bag=hashlib.sha256(bag.read_bytes()).hexdigest(),
    )
    (dest / "live.json").write_text(json.dumps(data, sort_keys=True, indent=2) + "\n")
    print(
        "Checked",
        data["messages"],
        "CDR messages,",
        data["tf_lookups"],
        "TF lookups and",
        data["pose_checks"],
        "Gazebo poses",
        flush=True,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("listen", "verify"))
    cli.add_argument("source", type=Path)
    cli.add_argument("dest", type=Path)
    cli.add_argument("--bag", type=Path, default=Path("/recorded.mcap"))
    args = cli.parse_args()
    with args.source.open() as stream:
        reference = [{k: float(v) for k, v in row.items()} for row in csv.DictReader(stream)]
    rclpy.init(args=[])
    try:
        if args.mode == "listen":
            observe(reference, args.dest)
        else:
            verify(reference, args.dest, args.bag)
    finally:
        rclpy.shutdown()
