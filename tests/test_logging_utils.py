"""Unit tests for rich logging, NO_COLOR compliance, JSONL formatting, and in-app ring buffer."""

from __future__ import annotations

import io
import json
import logging
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sniff_sniff.logging_utils import (
    ANSI_RESET,
    MOTION_LEVEL,
    ColorTerminalFormatter,
    JsonLinesFormatter,
    RingBufferLogHandler,
    configure_logging,
    format_duration_human,
    format_session_summary,
    get_logger,
    get_ring_buffer,
    log_motion,
    should_use_color,
)


class _FakeStream(io.StringIO):
    def __init__(self, tty: bool) -> None:
        super().__init__()
        self._tty = tty

    def isatty(self) -> bool:
        return self._tty


class TestLoggingUtils(unittest.TestCase):
    def test_should_use_color_respects_flags_and_no_color_env(self) -> None:
        tty = _FakeStream(True)
        non_tty = _FakeStream(False)

        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("NO_COLOR", None)
            self.assertTrue(should_use_color(tty))
            self.assertFalse(should_use_color(non_tty))
            self.assertFalse(should_use_color(tty, no_color=True))
            self.assertTrue(should_use_color(non_tty, force_color=True))

        with mock.patch.dict(os.environ, {"NO_COLOR": "1"}, clear=False):
            self.assertFalse(should_use_color(tty))
            self.assertTrue(should_use_color(tty, force_color=True))

    def test_formatters_and_motion_level(self) -> None:
        rec = logging.LogRecord(
            name="sniff_sniff.runtime",
            level=MOTION_LEVEL,
            pathname=__file__,
            lineno=1,
            msg="Laptop triggered MOTION (delta 5.2 dB)",
            args=(),
            exc_info=None,
        )
        colored = ColorTerminalFormatter(use_color=True).format(rec)
        plain = ColorTerminalFormatter(use_color=False).format(rec)
        jsonl = JsonLinesFormatter().format(rec)

        self.assertIn("[MOTION!]", colored)
        self.assertIn(ANSI_RESET, colored)
        self.assertIn("[MOTION!]", plain)
        self.assertNotIn(ANSI_RESET, plain)

        parsed = json.loads(jsonl)
        self.assertEqual(parsed["level"], "MOTION")
        self.assertEqual(parsed["component"], "runtime")
        self.assertIn("delta 5.2 dB", parsed["message"])

    def test_ring_buffer_cap_and_level_filtering(self) -> None:
        ring = RingBufferLogHandler(maxlen=5)
        for idx in range(7):
            lvl = MOTION_LEVEL if idx % 2 == 0 else logging.INFO
            ring.emit(
                logging.LogRecord(
                    name="sniff_sniff.test",
                    level=lvl,
                    pathname=__file__,
                    lineno=1,
                    msg=f"event-{idx}",
                    args=(),
                    exc_info=None,
                )
            )
        all_entries = ring.get_entries(level="ALL", limit=50)
        self.assertEqual(len(all_entries), 5)
        self.assertEqual(all_entries[0]["message"], "event-2")
        self.assertEqual(all_entries[-1]["message"], "event-6")

        motion_only = ring.get_entries(level="MOTION", limit=50)
        self.assertTrue(all(e["level"] == "MOTION" for e in motion_only))
        self.assertEqual(len(motion_only), 3)

    def test_configure_logging_writes_rotating_file_and_ring_buffer(self) -> None:
        buf = _FakeStream(False)
        with tempfile.TemporaryDirectory() as tmp:
            log_dir = Path(tmp)
            root_logger = configure_logging(
                level="debug",
                log_dir=log_dir,
                enable_file=True,
                json_output=True,
                no_color=True,
                stream=buf,
            )
            try:
                child = get_logger("unit_test")
                child.info("booting sensor pipeline")
                log_motion(child, "motion pulse detected")

                lines = [ln for ln in buf.getvalue().splitlines() if ln.strip()]
                self.assertEqual(len(lines), 2)
                self.assertEqual(json.loads(lines[1])["level"], "MOTION")

                log_file = log_dir / "sniff_app.jsonl"
                self.assertTrue(log_file.is_file())
                content = log_file.read_text(encoding="utf-8")
                self.assertIn("booting sensor pipeline", content)
                self.assertIn('"level": "MOTION"', content)

                ring_entries = get_ring_buffer().get_entries(level="MOTION", limit=10)
                self.assertTrue(any("motion pulse detected" in e["message"] for e in ring_entries))
            finally:
                for h in list(root_logger.handlers):
                    root_logger.removeHandler(h)
                    if h is not get_ring_buffer():
                        h.close()

    def test_format_session_summary_plain_and_colored(self) -> None:
        self.assertEqual(format_duration_human(12.3), "12.3s")
        self.assertEqual(format_duration_human(125.0), "2m 05s")
        self.assertEqual(format_duration_human(3665.0), "1h 01m 05s")

        sample = {
            "version": "0.5.0",
            "commit_hash": "abc1234",
            "mode": "hybrid",
            "endpoint_label": "Web Dashboard :8765",
            "started_at": "18:00:00",
            "ended_at": "18:05:10",
            "duration_s": 310.0,
            "kpis": {"total_motion_events": 4, "active_time_pct": 12.5, "peak_delta_db": 6.2},
            "markers_count": 2,
            "sensors": [
                {
                    "label": "Laptop (wlp2s0)",
                    "samples_seen": 1000,
                    "motion_count": 4,
                    "recalibrated_count": 1,
                    "avg_rssi": -44.2,
                }
            ],
            "adb_devices": [{"serial": "192.168.100.76:5555", "transport": "TCP", "model": "TECNO CM6"}],
            "lan_hosts_count": 5,
            "subnet_cidr": "192.168.100.0/24",
            "nearby_aps_count": 9,
            "watched_aps_count": 2,
            "csv_log_path": "logs/rssi_test.csv",
            "csv_log_bytes": 40960,
            "app_log_path": "logs/sniff_app.log",
        }
        plain = format_session_summary(sample, use_color=False)
        colored = format_session_summary(sample, use_color=True)
        self.assertIn("5m 10s", plain)
        self.assertIn("TECNO CM6", plain)
        self.assertIn("5 host(s) on 192.168.100.0/24", plain)
        self.assertIn("40 KB", plain)
        self.assertNotIn(ANSI_RESET, plain)
        self.assertIn(ANSI_RESET, colored)


if __name__ == "__main__":
    unittest.main()
