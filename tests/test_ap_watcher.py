"""Unit tests for MultiApWatcher and dynamic SessionLogger sensor rolling."""

from __future__ import annotations

import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sniff_sniff.sensors.ap_watcher import MultiApWatcher, validate_bssid
from sniff_sniff.sensors.scanner import AccessPoint
from sniff_sniff.storage.logger import SessionLogger, list_sessions


class TestApWatcherAndCsvRoll(unittest.TestCase):
    def test_validate_bssid(self) -> None:
        self.assertEqual(validate_bssid("AA:BB:CC:DD:EE:FF"), "aa:bb:cc:dd:ee:ff")
        for bad in ("invalid", "aa:bb:cc", "gg:bb:cc:dd:ee:ff"):
            with self.assertRaises(ValueError):
                validate_bssid(bad)

    def test_watchlist_lifecycle_and_motion_detection(self) -> None:
        updates: list[list[dict[str, object]]] = []
        stop = threading.Event()
        watcher = MultiApWatcher(
            scan_fn=lambda: [],
            on_update=updates.append,
            stop_event=stop,
            max_watched=2,
        )

        watcher.add("ec:a2:a0:13:e8:a9", "NeighborNet")
        watcher.add("88:bd:09:f6:17:16", "Upstairs")
        with self.assertRaises(ValueError):
            watcher.add("aa:bb:cc:dd:ee:01", "TooMany")

        # Feed 4 steady scans -> CALIBRATING (3) then STILL (1)
        t = 100.0
        for _ in range(4):
            items = watcher.ingest_scan(
                [AccessPoint("laptop", "ec:a2:a0:13:e8:a9", "NeighborNet", 2457, -75)],
                now=t,
            )
            t += 4.0
        neighbor = next(i for i in items if i["bssid"] == "ec:a2:a0:13:e8:a9")
        self.assertEqual(neighbor["state"], "STILL")

        # Sudden 8 dB drop triggers MOTION on the unconnected AP
        items = watcher.ingest_scan(
            [AccessPoint("laptop", "ec:a2:a0:13:e8:a9", "NeighborNet", 2457, -83)],
            now=t,
        )
        neighbor = next(i for i in items if i["bssid"] == "ec:a2:a0:13:e8:a9")
        self.assertEqual(neighbor["state"], "MOTION")
        self.assertEqual(neighbor["motion_count"], 1)

        # Remove & clear
        watcher.remove("ec:a2:a0:13:e8:a9")
        self.assertEqual(len(watcher.list_items()), 1)
        watcher.clear()
        self.assertEqual(len(watcher.list_items()), 0)

    def test_session_logger_rolls_file_on_hot_attach(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log_dir = Path(tmp)
            logger = SessionLogger(log_dir, ["laptop"], mode="laptop")
            first_file = logger.current_path
            logger.update_sensors(["laptop", "phone"])
            second_file = logger.current_path
            logger.close()

            self.assertNotEqual(first_file, second_file)
            sessions = list_sessions(log_dir)
            self.assertEqual(len(sessions), 2)
            sensor_sets = [s.sensor_ids for s in sessions]
            self.assertIn(["laptop"], sensor_sets)
            self.assertIn(["laptop", "phone"], sensor_sets)


if __name__ == "__main__":
    unittest.main()
