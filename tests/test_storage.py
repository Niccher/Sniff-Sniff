"""Unit tests for CSV session logging, rotation, and path-traversal protection."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sniff_sniff.dsp.fusion import RoomSnapshot
from sniff_sniff.storage.logger import (
    SessionLogger,
    list_sessions,
    load_session_series,
    resolve_safe_session_path,
)


class TestStorage(unittest.TestCase):
    def _sample_snapshot(self, elapsed: float) -> RoomSnapshot:
        return RoomSnapshot(
            timestamp="2026-01-01T10:00:00.000",
            elapsed_s=elapsed,
            room_state="STILL",
            intensity=10,
            active_motion_paths=[],
            sensors=[
                {
                    "sensor_id": "laptop",
                    "rssi": -43.0,
                    "baseline": -43.0,
                    "delta": 0.0,
                    "std": 0.2,
                    "state": "STILL",
                }
            ],
        )

    def test_logger_writes_rotates_and_loads_session(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log_dir = Path(tmp)
            logger = SessionLogger(log_dir, ["laptop"], max_bytes=1024, mode="laptop")
            for i in range(40):
                logger.write(self._sample_snapshot(i * 0.3))
            logger.close()

            sessions = list_sessions(log_dir)
            self.assertGreaterEqual(len(sessions), 2)
            self.assertEqual(sessions[0].sensor_ids, ["laptop"])

            loaded = load_session_series(log_dir, sessions[0].filename)
            self.assertEqual(loaded["sensor_ids"], ["laptop"])
            self.assertGreater(loaded["total_rows"], 0)

    def test_path_traversal_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log_dir = Path(tmp)
            for bad in ("../etc/passwd", "..\\secret.csv", "nested/file.csv", "bad name.csv", "file.txt"):
                with self.assertRaises(ValueError):
                    resolve_safe_session_path(log_dir, bad)


if __name__ == "__main__":
    unittest.main()
