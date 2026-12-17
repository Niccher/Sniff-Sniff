"""Unit tests for AdaptiveMotionDetector (calibration, hysteresis, auto-settle, BSSID roam)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sniff_sniff.config import DetectorProfile
from sniff_sniff.dsp.detector import AdaptiveMotionDetector


class TestAdaptiveMotionDetector(unittest.TestCase):
    def _make_detector(self, **overrides: float | int) -> AdaptiveMotionDetector:
        defaults: dict[str, float | int] = {
            "baseline_window": 20,
            "jitter_window": 5,
            "warmup_samples": 5,
            "delta_enter": 2.5,
            "delta_exit": 1.5,
            "std_enter": 1.2,
            "std_exit": 0.8,
            "exit_cooldown_s": 1.0,
            "settle_std": 0.4,
            "settle_seconds": 3.0,
            "stale_after_s": 4.0,
        }
        defaults.update(overrides)
        prof = DetectorProfile(**defaults)  # type: ignore[arg-type]
        return AdaptiveMotionDetector("laptop", "Laptop (wlp2s0)", "laptop", prof)

    def test_calibration_then_still_then_motion_and_recovery(self) -> None:
        det = self._make_detector()
        t = 100.0
        for _ in range(5):
            snap, ev = det.update(-43.0, t)
            self.assertEqual(snap.state, "CALIBRATING")
            self.assertIsNone(ev)
            t += 0.3

        snap, ev = det.update(-43.0, t)
        self.assertEqual(snap.state, "STILL")
        self.assertIsNone(ev)
        t += 0.3

        # Strong 6 dB drop triggers MOTION_START
        snap, ev = det.update(-49.0, t)
        self.assertEqual(snap.state, "MOTION")
        self.assertEqual(ev, "MOTION_START")
        self.assertEqual(snap.motion_count, 1)
        t += 0.3

        # Return to -43.0 for enough samples so jitter clears + cooldown passes -> STILL
        last_ev = None
        for _ in range(12):
            snap, ev = det.update(-43.0, t)
            if ev is not None:
                last_ev = ev
            t += 0.3
        self.assertEqual(snap.state, "STILL")
        self.assertEqual(last_ev, "MOTION_END")

    def test_auto_settle_prevents_baseline_sticking(self) -> None:
        """If a sensor moves to a new steady plateau (like our TECNO CM6 test), it re-locks to STILL."""
        det = self._make_detector(settle_seconds=2.0)
        t = 200.0
        for _ in range(6):
            det.update(-49.0, t)
            t += 0.3

        # Jump to -44 dB and stay completely flat there
        snap, ev = det.update(-44.0, t)
        self.assertEqual(snap.state, "MOTION")
        self.assertEqual(ev, "MOTION_START")

        recal_ev = None
        for _ in range(25):
            t += 0.3
            snap, ev = det.update(-44.0, t)
            if ev == "RECALIBRATED":
                recal_ev = ev
                break

        self.assertEqual(recal_ev, "RECALIBRATED")
        self.assertEqual(snap.state, "STILL")
        self.assertEqual(snap.baseline, -44.0)
        self.assertEqual(snap.recalibrated_count, 1)

    def test_bssid_roam_resets_baseline(self) -> None:
        det = self._make_detector()
        t = 300.0
        for _ in range(6):
            det.update(-45.0, t, bssid="aa:bb:cc:dd:ee:01")
            t += 0.3
        self.assertEqual(det.snapshot.state, "STILL")

        # Roam to a different AP with a much lower RSSI -> should recalibrate, not false-alarm
        snap, ev = det.update(-68.0, t, bssid="aa:bb:cc:dd:ee:02")
        self.assertEqual(ev, "BSSID_ROAM")
        self.assertEqual(snap.state, "CALIBRATING")
        self.assertEqual(snap.motion_count, 0)

    def test_stale_and_offline_health_marking(self) -> None:
        det = self._make_detector(stale_after_s=3.0)
        det.update(-45.0, 10.0)
        snap = det.mark_health(15.0, online=True)
        self.assertEqual(snap.state, "STALE")
        snap = det.mark_health(16.0, online=False, error="ADB lost")
        self.assertEqual(snap.state, "OFFLINE")
        self.assertEqual(snap.error, "ADB lost")


if __name__ == "__main__":
    unittest.main()
