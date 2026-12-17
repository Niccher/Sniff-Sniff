"""Unit tests for Linux iw, /proc/net/wireless, ADB status, and AP scan parsers."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sniff_sniff.config import validate_adb_target, validate_interface_name
from sniff_sniff.doctor import parse_adb_devices_output, parse_iw_dev_interfaces, parse_iw_link
from sniff_sniff.sensors.android_adb import parse_adb_wifi_status_line
from sniff_sniff.sensors.laptop import (
    parse_macos_wifi_info,
    parse_proc_net_wireless,
    parse_windows_netsh_interface,
)
from sniff_sniff.sensors.scanner import (
    parse_adb_scan_results,
    parse_netsh_scan_output,
    parse_nmcli_scan_output,
)


class TestParsers(unittest.TestCase):
    def test_parse_iw_dev_and_link(self) -> None:
        iw_dev = """
phy#0
    Unnamed/non-netdev interface
        type P2P-device
    Interface wlp2s0
        ifindex 3
        type managed
"""
        self.assertEqual(parse_iw_dev_interfaces(iw_dev), ["wlp2s0"])

        iw_link = """
Connected to 4c:f9:5d:c3:2b:34 (on wlp2s0)
    SSID: Porpoise
    freq: 2442.0
    signal: -43 dBm
"""
        info = parse_iw_link("wlp2s0", iw_link)
        self.assertTrue(info.connected)
        self.assertEqual(info.ssid, "Porpoise")
        self.assertEqual(info.bssid, "4c:f9:5d:c3:2b:34")
        self.assertEqual(info.signal_dbm, -43.0)
        self.assertEqual(info.freq_mhz, 2442)

        self.assertFalse(parse_iw_link("wlp2s0", "Not connected.").connected)

    def test_parse_proc_net_wireless(self) -> None:
        sample = """Inter-| sta-|   Quality        |   Discarded packets
 face | tus | link level noise |  nwid  crypt   frag  retry   misc
wlp2s0: 0000   67.  -43.  -256        0      0      0      0      0
"""
        self.assertEqual(parse_proc_net_wireless(sample, "wlp2s0"), -43.0)
        self.assertIsNone(parse_proc_net_wireless(sample, "wlan9"))

    def test_parse_adb_devices_and_wifi_status(self) -> None:
        devs_out = """List of devices attached
192.168.100.76:5555    device product:CM6 model:TECNO_CM6 device:TECNO-CM6 transport_id:1
ABC12345               unauthorized usb:1-2
"""
        devs = parse_adb_devices_output(devs_out)
        self.assertEqual(len(devs), 2)
        self.assertEqual(devs[0].serial, "192.168.100.76:5555")
        self.assertEqual(devs[0].state, "device")
        self.assertEqual(devs[0].model, "TECNO_CM6")
        self.assertEqual(devs[0].transport, "tcp")

        status_line = (
            'WifiInfo: SSID: "Porpoise", BSSID: 4c:f9:5d:c3:2b:34, '
            "RSSI: -51, Link speed: 65Mbps, Tx Link speed: 65Mbps, Rx Link speed: 72Mbps, Frequency: 2442MHz"
        )
        sample = parse_adb_wifi_status_line(status_line, 1234.5)
        self.assertIsNotNone(sample)
        assert sample is not None
        self.assertEqual(sample.rssi, -51.0)
        self.assertEqual(sample.ssid, "Porpoise")
        self.assertEqual(sample.bssid, "4c:f9:5d:c3:2b:34")
        self.assertEqual(sample.freq_mhz, 2442)
        self.assertEqual(sample.tx_mbps, 65.0)
        self.assertEqual(sample.rx_mbps, 72.0)

    def test_parse_scan_outputs(self) -> None:
        adb_scan = """
    BSSID              Frequency      RSSI           Age(sec)     SSID                                 Flags
  ec:a2:a0:13:e8:a9       2457        -75            445.429    HomeNet                           [WPA2-PSK-CCMP-128][ESS]
  86:c6:65:43:ec:71       5500        -91            >1000.0                                      [WPA2-PSK-CCMP-128][ESS]
"""
        aps = parse_adb_scan_results(adb_scan)
        self.assertEqual(len(aps), 2)
        self.assertEqual(aps[0].ssid, "HomeNet")
        self.assertEqual(aps[0].rssi_dbm, -75)
        self.assertEqual(aps[1].ssid, "(hidden)")

        nmcli_out = r"4C\:F9\:5D\:C3\:2B\:34:Porpoise:2442 MHz:84:WPA2"
        nm_aps = parse_nmcli_scan_output(nmcli_out)
        self.assertEqual(len(nm_aps), 1)
        self.assertEqual(nm_aps[0].bssid, "4c:f9:5d:c3:2b:34")
        self.assertEqual(nm_aps[0].freq_mhz, 2442)

    def test_input_validation_blocks_injection(self) -> None:
        self.assertEqual(validate_interface_name("wlp2s0"), "wlp2s0")
        self.assertEqual(validate_adb_target("192.168.100.76:5555"), "192.168.100.76:5555")
        with self.assertRaises(ValueError):
            validate_interface_name("wlp2s0; rm -rf /")
        with self.assertRaises(ValueError):
            validate_adb_target("192.168.1.1 && id")

    def test_windows_and_macos_wifi_parsers(self) -> None:
        win_iface = """
    Name                   : Wi-Fi
    SSID                   : Porpoise
    BSSID                  : 4c:f9:5d:c3:2b:34
    Channel                : 7
    Receive rate (Mbps)    : 144.4
    Transmit rate (Mbps)   : 130
    Signal                 : 84%
"""
        w_sample = parse_windows_netsh_interface(win_iface, 500.0)
        self.assertIsNotNone(w_sample)
        assert w_sample is not None
        self.assertEqual(w_sample.ssid, "Porpoise")
        self.assertEqual(w_sample.rssi, -58.0)
        self.assertEqual(w_sample.freq_mhz, 2442)
        self.assertEqual(w_sample.tx_mbps, 130.0)

        mac_out = """
WIFI
    SSID                 : Porpoise
    BSSID                : 4c:f9:5d:c3:2b:34
    RSSI                 : -47 dBm
    Tx Rate              : 240 Mbps
"""
        m_sample = parse_macos_wifi_info(mac_out, 501.0)
        self.assertIsNotNone(m_sample)
        assert m_sample is not None
        self.assertEqual(m_sample.rssi, -47.0)
        self.assertEqual(m_sample.tx_mbps, 240.0)

        win_scan = """
SSID 1 : Porpoise
    Authentication          : WPA2-Personal
    BSSID 1                 : 4c:f9:5d:c3:2b:34
         Signal             : 90%
         Channel            : 7
"""
        w_aps = parse_netsh_scan_output(win_scan)
        self.assertEqual(len(w_aps), 1)
        self.assertEqual(w_aps[0].ssid, "Porpoise")
        self.assertEqual(w_aps[0].rssi_dbm, -55)
        self.assertEqual(w_aps[0].freq_mhz, 2442)

    def test_laptop_sensor_auto_failover_switches_interface(self) -> None:
        import threading
        from unittest import mock

        from sniff_sniff.sensors.base import Sample
        from sniff_sniff.sensors.laptop import LaptopWifiSensor

        stop = threading.Event()
        with mock.patch("sniff_sniff.sensors.laptop.sys.platform", "linux"):
            sensor = LaptopWifiSensor("wlp2s0", 0.3, stop, enable_ping=False)
            sample = Sample(rssi=-48.0, timestamp=100.0, ssid="BackupNet")
            with (
                mock.patch(
                    "sniff_sniff.sensors.laptop.discover_wireless_interfaces",
                    return_value=["wlp2s0", "wlan1"],
                ),
                mock.patch.object(sensor, "_poll_linux", return_value=sample),
            ):
                switched = sensor._try_failover_interface()
                self.assertEqual(switched, "wlan1")
                self.assertEqual(sensor.interface, "wlan1")
                self.assertEqual(sensor.label, "Laptop (wlan1)")
                latest, online, _ = sensor.read_latest()
                self.assertEqual(latest, sample)
                self.assertTrue(online)


if __name__ == "__main__":
    unittest.main()
