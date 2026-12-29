"""Offline cross-checks of ROS, MoveIt and Gazebo readbacks against MCAP."""

import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from checks.live import BASE, verify


class LiveCapture(unittest.TestCase):
    def test_clocks_and_pose_readback(self):
        result = verify()
        self.assertEqual(result["extra_credit_ms"], 1070)
        self.assertEqual(result["poses_per_run"], 1488)
        self.assertGreater(result["frames_with_different_scene_clocks"], 0)

    def test_tampered_observations(self):
        with TemporaryDirectory() as work:
            copy = Path(work) / "observations"
            shutil.copytree(BASE, copy)
            for filename, key, what in [
                ("received.csv", "recorded_ns", "1"),
                ("scene.csv", "tool_z", "0.004"),
                ("scene-repeat.csv", "carrier_x", "nan"),
                ("moveit.csv", "collision", "1"),
                ("moveit.csv", "tool_y", "-0.2"),
            ]:
                with self.subTest(file=filename, key=key):
                    p = copy / filename
                    original = p.read_text()
                    lines = original.splitlines()
                    fields = lines[123].split(",")
                    fields[lines[0].split(",").index(key)] = what
                    lines[123] = ",".join(fields)
                    p.write_text("\n".join(lines) + "\n")
                    with self.assertRaises(ValueError):
                        verify(copy)
                    p.write_text(original)
            (copy / "scene-repeat.csv").write_bytes((copy / "scene.csv").read_bytes())
            with self.assertRaisesRegex(ValueError, "Identical scene clocks"):
                verify(copy)
