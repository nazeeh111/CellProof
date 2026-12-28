import json
import struct
import unittest

from checks.recording import BAG, EPOCH, JOINT, TF, decode, evaluate, inspect, read


class Recording(unittest.TestCase):
    def test_recover_duplicate_from_ros_data(self):
        expected = json.loads(BAG.with_name("reconciliation.json").read_text())
        self.assertEqual(inspect(), expected)
        self.assertEqual(expected["messages"], 4464)
        self.assertEqual(
            expected["deposits"],
            [
                dict(first_sample_ms=t, bin=b)
                for t, b in [(560, "good"), (1290, "reject"), (1960, "good")]
            ],
        )
        self.assertEqual(expected["edited_counts"], expected["physical_counts"])

    def test_reject_timing_and_chunk_damage(self):
        # The header is one nanosecond ahead of the logged observation.
        with self.assertRaisesRegex(ValueError, "Observation time mismatch"):
            decode(JOINT, b"\x00\x01\x00\x00" + struct.pack("<iI", 1, 1), EPOCH)
        broken = bytearray(BAG.read_bytes())
        broken[len(broken) // 2] ^= 1
        with self.assertRaisesRegex(ValueError, "Chunk CRC"):
            read(bytes(broken))

    def test_reject_reversed_axis(self):
        frames = read(BAG.read_bytes())
        f = next(f for f in frames if f[JOINT]["z_extension"] > 0)
        f[TF]["slide", "tool"] = (0.0, 0.0, f[JOINT]["z_extension"])
        with self.assertRaisesRegex(ValueError, "Signed frame"):
            evaluate(frames)

    def test_reject_swapped_tray_and_extra_credit(self):
        frames = read(BAG.read_bytes())
        x, y, z = frames[56][TF]["base", "carrier"]
        frames[56][TF]["base", "carrier"] = (x, -y, z)
        with self.assertRaisesRegex(ValueError, "Carrier missed"):
            evaluate(frames)
        frames[56][TF]["base", "carrier"] = (x, y, z)
        frames[107]["edited_good"] += 1
        with self.assertRaisesRegex(ValueError, "Edited receipt"):
            evaluate(frames)
