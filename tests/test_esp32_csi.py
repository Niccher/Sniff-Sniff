"""Unit tests for the plug-and-play ESP32-S3 CSI parser and UDP listener sensor."""

from __future__ import annotations

import json
import socket
import sys
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sniff_sniff.sensors.esp32_csi import (
    Esp32CsiSensor,
    compute_iq_amplitudes,
    parse_esp32_csi_line,
)


class TestEsp32Csi(unittest.TestCase):
    def test_compute_iq_amplitudes(self) -> None:
        amps = compute_iq_amplitudes([3, 4, 0, -5, 6, 8])
        self.assertEqual(amps, [5.0, 5.0, 10.0])

    def test_parse_espressif_csv_and_json_frames(self) -> None:
        csv_line = (
            'CSI_DATA,42,ec:a2:a0:13:e8:a9,-46,1,0,0,0,0,0,0,0,0,0,0,0,7,0,0,0,'
            '"[3,4,6,8,0,5,5,12]"'
        )
        frame = parse_esp32_csi_line(csv_line, now=100.0)
        self.assertIsNotNone(frame)
        assert frame is not None
        self.assertEqual(frame.mac, "ec:a2:a0:13:e8:a9")
        self.assertEqual(frame.rssi_dbm, -46.0)
        self.assertEqual(frame.channel, 7)
        self.assertEqual(frame.subcarrier_count, 4)
        self.assertEqual(frame.amplitudes, (5.0, 10.0, 5.0, 13.0))

        json_line = json.dumps(
            {"mac": "AA:BB:CC:DD:EE:FF", "rssi": -51.5, "channel": 36, "csi": [3, 4, 0, 10]}
        )
        jframe = parse_esp32_csi_line(json_line, now=200.0)
        self.assertIsNotNone(jframe)
        assert jframe is not None
        self.assertEqual(jframe.mac, "aa:bb:cc:dd:ee:ff")
        self.assertEqual(jframe.rssi_dbm, -51.5)
        self.assertEqual(jframe.channel, 36)
        self.assertEqual(jframe.subcarrier_count, 2)
        self.assertAlmostEqual(jframe.mean_amplitude, 7.5, places=2)

        self.assertIsNone(parse_esp32_csi_line("random noise line", now=300.0))
        self.assertIsNone(parse_esp32_csi_line("{bad json", now=300.0))

    def test_live_udp_sensor_receives_packet(self) -> None:
        # Reserve an ephemeral free UDP port
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
        probe.close()

        stop = threading.Event()
        sensor = Esp32CsiSensor(stop, udp_port=port)
        sensor.start()
        try:
            sender = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            payload = json.dumps(
                {"mac": "11:22:33:44:55:66", "rssi": -44.0, "channel": 6, "csi": [3, 4, 6, 8]}
            ).encode("utf-8")
            deadline = time.monotonic() + 2.0
            sample = None
            while time.monotonic() < deadline:
                sender.sendto(payload, ("127.0.0.1", port))
                time.sleep(0.05)
                sample, _, _ = sensor.read_latest()
                if sample is not None:
                    break
            sender.close()

            self.assertIsNotNone(sample)
            assert sample is not None
            self.assertEqual(sample.rssi, -44.0)
            self.assertEqual(sample.bssid, "11:22:33:44:55:66")
            self.assertEqual(sample.freq_mhz, 2437)
            frame = sensor.latest_frame
            self.assertIsNotNone(frame)
            assert frame is not None
            self.assertEqual(frame.subcarrier_count, 2)
        finally:
            stop.set()
            sensor.stop()


if __name__ == "__main__":
    unittest.main()
