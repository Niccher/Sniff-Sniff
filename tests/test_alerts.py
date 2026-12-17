"""Unit tests for debounced motion alerts and webhook URL validation."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sniff_sniff.alerts import MotionNotifier, validate_webhook_url
from sniff_sniff.dsp.fusion import MotionEvent


class TestAlerts(unittest.TestCase):
    def test_webhook_url_validation(self) -> None:
        self.assertEqual(
            validate_webhook_url("http://127.0.0.1:9000/hook"),
            "http://127.0.0.1:9000/hook",
        )
        self.assertEqual(
            validate_webhook_url("https://example.local/notify"),
            "https://example.local/notify",
        )
        for bad in ("file:///etc/passwd", "javascript:alert(1)", "not-a-url", "http://"):
            with self.assertRaises(ValueError):
                validate_webhook_url(bad)

    def test_notifier_cooldown_and_event_filtering(self) -> None:
        notifier = MotionNotifier(desktop_enabled=True, cooldown_s=10.0)
        self.assertTrue(notifier.active)
        self.assertTrue(notifier.should_dispatch(100.0))
        self.assertFalse(notifier.should_dispatch(105.0))  # within cooldown
        self.assertTrue(notifier.should_dispatch(111.0))  # after cooldown
        self.assertEqual(notifier.sent_count, 2)

        # Non-MOTION_START events never dispatch
        end_ev = MotionEvent(
            timestamp="2026-01-01T10:00:00",
            elapsed_s=5.0,
            sensor_id="laptop",
            sensor_label="Laptop",
            kind="MOTION_END",
            rssi=-43.0,
            delta=0.5,
            message="returned to still",
        )
        self.assertFalse(notifier.notify(end_ev, now=200.0))

        # Inactive notifier never dispatches
        idle = MotionNotifier()
        self.assertFalse(idle.active)
        self.assertFalse(idle.should_dispatch(300.0))


if __name__ == "__main__":
    unittest.main()
