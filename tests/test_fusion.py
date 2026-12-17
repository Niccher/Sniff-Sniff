"""Unit tests for RoomFusionEngine in both standalone (1-sensor) and hybrid (2-sensor) modes."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sniff_sniff.config import ANDROID_ADB_PROFILE, LAPTOP_PROFILE
from sniff_sniff.dsp.detector import AdaptiveMotionDetector
from sniff_sniff.dsp.fusion import RoomFusionEngine


class TestRoomFusionEngine(unittest.TestCase):
    def test_standalone_single_sensor_room_states(self) -> None:
        fusion = RoomFusionEngine()
        fusion.register(AdaptiveMotionDetector("laptop", "Laptop (wlp2s0)", "laptop", LAPTOP_PROFILE))

        t = 10.0
        for i in range(9):
            fusion.ingest("laptop", -42.0, t + i * 0.3, i * 0.3)
        snap = fusion.build_snapshot(2.7)
        self.assertEqual(snap.room_state, "STILL")
        self.assertEqual(snap.active_motion_paths, [])

        _, ev = fusion.ingest("laptop", -50.0, t + 3.0, 3.0)
        snap = fusion.build_snapshot(3.0, latest_event=ev)
        self.assertEqual(snap.room_state, "MOTION")
        self.assertEqual(snap.active_motion_paths, ["Laptop (wlp2s0)"])
        self.assertIsNotNone(snap.latest_event)

    def test_hybrid_multi_path_motion_detection(self) -> None:
        fusion = RoomFusionEngine()
        fusion.register(AdaptiveMotionDetector("laptop", "Laptop", "laptop", LAPTOP_PROFILE))
        fusion.register(AdaptiveMotionDetector("phone", "Phone", "android_adb", ANDROID_ADB_PROFILE))

        t = 50.0
        for i in range(9):
            fusion.ingest("laptop", -43.0, t + i * 0.3, i * 0.3)
            fusion.ingest("phone", -48.0, t + i * 0.3, i * 0.3)

        self.assertEqual(fusion.build_snapshot(3.0).room_state, "STILL")

        fusion.ingest("laptop", -51.0, t + 3.0, 3.0)
        self.assertEqual(fusion.build_snapshot(3.0).room_state, "MOTION")

        fusion.ingest("phone", -56.0, t + 3.3, 3.3)
        snap = fusion.build_snapshot(3.3)
        self.assertEqual(snap.room_state, "MULTI_PATH_MOTION")
        self.assertEqual(len(snap.active_motion_paths), 2)

    def test_live_threshold_update_and_recalibrate(self) -> None:
        fusion = RoomFusionEngine()
        fusion.register(AdaptiveMotionDetector("laptop", "Laptop", "laptop", LAPTOP_PROFILE))
        updated = fusion.update_thresholds_all(delta_enter=4.0, std_enter=2.0)
        self.assertEqual(updated["laptop"]["delta_enter"], 4.0)
        self.assertEqual(updated["laptop"]["std_enter"], 2.0)

        fusion.recalibrate_all()
        self.assertEqual(fusion.get_detector("laptop").snapshot.state, "CALIBRATING")  # type: ignore[union-attr]


if __name__ == "__main__":
    unittest.main()
