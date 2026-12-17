"""Unit tests for the pure-Python 802.11 Radiotap + Beacon binary frame parser."""

from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sniff_sniff.sensors.monitor_beacon import parse_radiotap_beacon


def _build_synthetic_radiotap_beacon(
    *,
    bssid_bytes: bytes = b"\x4c\xf9\x5d\xc3\x2b\x34",
    ssid: bytes = b"Porpoise",
    rssi_dbm: int = -44,
    freq_mhz: int = 2442,
    frame_type: int = 0,
    subtype: int = 8,
) -> bytes:
    # Present mask: bit 0 (TSFT, 8B), bit 1 (Flags, 1B), bit 2 (Rate, 1B),
    # bit 3 (Channel, 4B @ align 2), bit 5 (dBm Antenna Signal, 1B signed)
    present = (1 << 0) | (1 << 1) | (1 << 2) | (1 << 3) | (1 << 5)
    # 8-byte header (ver=0, pad=0, len=?) + 8B TSFT + 1B flags + 1B rate + 4B channel + 1B rssi = 23B
    rt_body = struct.pack("<QBBHHb", 123456789, 0x00, 2, freq_mhz, 0x00A0, rssi_dbm)
    rt_len = 8 + len(rt_body)
    rt_hdr = struct.pack("<BBHI", 0, 0, rt_len, present) + rt_body

    # 802.11 MAC header (24 bytes): FC(2) + Dur(2) + DA(6) + SA(6) + BSSID(6) + Seq(2)
    fc = (frame_type << 2) | (subtype << 4)
    mac_hdr = (
        struct.pack("<HH", fc, 0)
        + b"\xff\xff\xff\xff\xff\xff"
        + bssid_bytes
        + bssid_bytes
        + struct.pack("<H", 0)
    )
    fixed_params = b"\x00" * 12  # 8B timestamp + 2B interval + 2B capability
    ssid_ie = struct.pack("<BB", 0, len(ssid)) + ssid
    return rt_hdr + mac_hdr + fixed_params + ssid_ie


class TestMonitorBeaconParser(unittest.TestCase):
    def test_parse_valid_beacon_and_hidden_ssid(self) -> None:
        pkt = _build_synthetic_radiotap_beacon(ssid=b"Porpoise", rssi_dbm=-44, freq_mhz=2442)
        frame = parse_radiotap_beacon(pkt, 1000.0)
        self.assertIsNotNone(frame)
        assert frame is not None
        self.assertEqual(frame.ssid, "Porpoise")
        self.assertEqual(frame.bssid, "4c:f9:5d:c3:2b:34")
        self.assertEqual(frame.rssi_dbm, -44)
        self.assertEqual(frame.freq_mhz, 2442)

        hidden_pkt = _build_synthetic_radiotap_beacon(ssid=b"", rssi_dbm=-71, subtype=5)
        hidden = parse_radiotap_beacon(hidden_pkt, 1001.0)
        self.assertIsNotNone(hidden)
        assert hidden is not None
        self.assertEqual(hidden.ssid, "(hidden)")
        self.assertEqual(hidden.rssi_dbm, -71)

    def test_ignore_non_beacon_and_truncated_packets(self) -> None:
        data_pkt = _build_synthetic_radiotap_beacon(frame_type=2, subtype=0)
        self.assertIsNone(parse_radiotap_beacon(data_pkt, 1002.0))

        for bad in (b"", b"\x00\x00\x08\x00", b"\x00" * 20, b"\x01\x00\x10\x00" + b"\x00" * 60):
            self.assertIsNone(parse_radiotap_beacon(bad, 1003.0))


if __name__ == "__main__":
    unittest.main()
