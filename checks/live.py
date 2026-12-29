"""Reconcile recorded middleware observations with an independent MCAP decode.

This offline verifier cannot establish how a file was produced. To collect
new observations use models/robotics/audit.bash inside the isolated image.
"""

import argparse
import csv
import json
import math
from hashlib import sha256
from pathlib import Path

from checks.recording import BAG, CHANNELS, EPOCH, JOINT, MODELS, TF, TICK, evaluate, need, read

BASE = BAG.parent / "live"


def rows(file):
    with file.open(newline="") as stream:
        return list(csv.DictReader(stream))


def vector(row, prefix=""):
    return tuple(float(row[prefix + k]) for k in "xyz")


def match(a, b):
    need(
        len(a) == len(b) and math.dist(a, b) < 1e-8, "Signed position differs from independent recording"
    )


def verify(folder=BASE, repeat=True):
    raw = BAG.read_bytes()
    frames = read(raw)
    facts = evaluate(frames)
    n = len(frames)
    report = json.loads((folder / "live.json").read_text())
    need(len(facts["original_updates_without_new_receipt"]) == 1, "Missing extra credit")
    expected = dict(
        channels={"/cellproof/" + k: n for k in CHANNELS},
        bag=sha256(raw).hexdigest(),
        tf_lookups=3 * n,
        ros_received=n,
        scene_frames=n,
        pose_checks=3 * n,
        moveit_states=n,
        edited=facts["edited_counts"],
        original=facts["original_counts"],
        physical=facts["physical_counts"],
        first_excess_ms=facts["original_updates_without_new_receipt"][0]["scan_ms"],
        messages=facts["messages"],
    )
    need(
        report == expected and n == 496 and report["first_excess_ms"] == 1070,
        "Recorded summary mismatch",
    )
    trajectory = rows(MODELS / "trajectory.csv")
    echoes = rows(folder / "received.csv")
    configs = rows(folder / "moveit.csv")
    scenes = [rows(folder / "scene.csv")]
    if repeat:
        scenes.append(rows(folder / "scene-repeat.csv"))
    need(
        all(len(group) == n for group in [trajectory, echoes, configs, *scenes]),
        "Missing sampled configuration",
    )
    prior = [-1] * len(scenes)
    unequal = 0
    for i, frame in enumerate(frames):
        joint = frame[JOINT]
        y, z = joint["y_travel"], joint["z_extension"]
        carrier = frame[TF][("base", "carrier")]
        ms = i * TICK // 10**6
        axis = trajectory[i]
        need(int(axis["ms"]) == ms, "Input time mismatch")
        match(vector(axis, "carrier_"), carrier)
        for key in ("good", "reject"):
            need(int(axis["credited_" + key]) == frame["edited_" + key], "Wrong recorded credit")
        echo = echoes[i]
        need(int(echo["recorded_ns"]) == EPOCH + i * TICK, "Subscription timestamp")
        for src in (axis, echo):
            match(tuple(float(src[k]) for k in ("y_travel", "z_extension")), (y, z))
        configuration = configs[i]
        need(
            int(configuration["ms"]) == ms
            and configuration["bounds"] == "1"
            and configuration["collision"] == "0",
            "MoveIt readback",
        )
        match(vector(configuration, "tool_"), (0, y, -z))
        for run, scene in enumerate(scenes):
            state = scene[i]
            stamp = int(state["gazebo_ns"])
            need(stamp > prior[run] and int(state["ms"]) == ms, "Scene timestamp or sample order")
            prior[run] = stamp
            match(vector(state, "slide_"), (0, y, 0))
            match(vector(state, "tool_"), (0, y, -z))
            match(vector(state, "carrier_"), carrier)
        unequal += len(set(prior)) > 1
    if repeat:
        need(unequal > 0, "Identical scene clocks do not document a second playback")
    return dict(
        poses_per_run=3 * n,
        scene_logs=len(scenes),
        subscriber_samples=n,
        planning_states=n,
        frames_with_different_scene_clocks=unequal,
        extra_credit_ms=report["first_excess_ms"],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?", default=BASE)
    parser.add_argument("--single", action="store_true", help="Check a new single replay")
    opts = parser.parse_args()
    print(verify(opts.folder, not opts.single))
