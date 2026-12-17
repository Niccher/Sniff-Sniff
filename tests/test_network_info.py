"""Unit tests for NIC hardware inspection, sticker generation, and LAN device parsing."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sniff_sniff.network_info import (
    NetworkCardInfo,
    PhoneHardwareInfo,
    build_laptop_stickers,
    build_phone_stickers,
    evaluate_chipset_verdict,
    freq_to_band_and_channel,
    parse_arp_a,
    parse_ip_neigh,
    parse_iw_dev_details,
    parse_iw_phy_modes,
    parse_iw_station_dump,
    parse_lspci_wifi_details,
)


class TestNetworkInfo(unittest.TestCase):
    def test_freq_to_band_and_channel(self) -> None:
        self.assertEqual(freq_to_band_and_channel(2412), ("2.4 GHz", 1))
        self.assertEqual(freq_to_band_and_channel(2442), ("2.4 GHz", 7))
        self.assertEqual(freq_to_band_and_channel(2484), ("2.4 GHz", 14))
        self.assertEqual(freq_to_band_and_channel(5180), ("5 GHz", 36))
        self.assertEqual(freq_to_band_and_channel(5745), ("5 GHz", 149))
        self.assertEqual(freq_to_band_and_channel(None), ("", None))

    def test_parse_lspci_wifi_details(self) -> None:
        sample = """
02:00.0 Network controller [0280]: Intel Corporation Wireless 8265 / 8275 [8086:24fd] (rev 78)
\tSubsystem: Intel Corporation Dual Band Wireless-AC 8265 [8086:1010]
\tKernel driver in use: iwlwifi
\tKernel modules: iwlwifi
"""
        chip, pci_id, drv = parse_lspci_wifi_details(sample)
        self.assertIn("Intel Corporation Wireless 8265", chip)
        self.assertEqual(pci_id, "8086:24fd")
        self.assertEqual(drv, "iwlwifi")

    def test_parse_iw_dev_station_and_phy(self) -> None:
        iw_dev = """
phy#0
\tInterface wlp2s0
\t\taddr 84:fd:d1:72:b0:b4
\t\tchannel 7 (2442 MHz), width: 40 MHz, center1: 2452 MHz
\t\ttxpower 22.00 dBm
"""
        details = parse_iw_dev_details(iw_dev, "wlp2s0")
        self.assertEqual(details["mac_address"], "84:fd:d1:72:b0:b4")
        self.assertEqual(details["channel"], 7)
        self.assertEqual(details["freq_mhz"], 2442)
        self.assertEqual(details["channel_width"], "40 MHz")
        self.assertEqual(details["tx_power_dbm"], 22.0)

        sta_dump = """
Station 4c:f9:5d:c3:2b:34 (on wlp2s0)
\ttx retries:\t42
\ttx failed:\t1
\ttx bitrate:\t144.4 MBit/s MCS 15 short GI
\trx bitrate:\t130.0 MBit/s MCS 14
"""
        sta = parse_iw_station_dump(sta_dump)
        self.assertEqual(sta["tx_retries"], 42)
        self.assertEqual(sta["tx_failed"], 1)
        self.assertEqual(sta["tx_bitrate_mbps"], 144.4)
        self.assertEqual(sta["rx_bitrate_mbps"], 130.0)

        iw_list = """
\tSupported interface modes:
\t\t * IBSS
\t\t * managed
\t\t * monitor
\tBand 1:
"""
        modes = parse_iw_phy_modes(iw_list)
        self.assertIn("monitor", modes)
        self.assertIn("managed", modes)

    def test_parse_ip_neigh_roles_and_ordering(self) -> None:
        neigh = """
192.168.100.99 dev wlp2s0 lladdr aa:bb:cc:dd:ee:99 STALE
192.168.100.76 dev wlp2s0 lladdr ee:07:2d:90:75:be REACHABLE
192.168.100.1 dev wlp2s0 lladdr 4c:f9:5d:c3:2b:34 REACHABLE
192.168.100.200 dev wlp2s0 FAILED
"""
        devices = parse_ip_neigh(
            neigh,
            local_ip="192.168.100.80",
            local_mac="84:fd:d1:72:b0:b4",
            local_iface="wlp2s0",
            gateway_ip="192.168.100.1",
            phone_ips={"192.168.100.76"},
        )
        # FAILED entry excluded; local host added
        ips = [d.ip for d in devices]
        self.assertEqual(ips, ["192.168.100.1", "192.168.100.80", "192.168.100.76", "192.168.100.99"])
        self.assertEqual(devices[0].role, "Gateway / Router")
        self.assertEqual(devices[1].role, "This Laptop")
        self.assertEqual(devices[2].role, "ADB Phone")
        self.assertEqual(devices[3].role, "LAN Host")

        # Also handle `ip -4 neigh show dev <iface>` format where `dev` column is omitted
        short_neigh = "192.168.100.1 lladdr 4c:f9:5d:c3:2b:34 REACHABLE\n"
        short_devs = parse_ip_neigh(
            short_neigh, local_iface="wlp2s0", gateway_ip="192.168.100.1"
        )
        self.assertEqual(len(short_devs), 1)
        self.assertEqual(short_devs[0].interface, "wlp2s0")
        self.assertEqual(short_devs[0].role, "Gateway / Router")

    def test_parse_arp_a_windows_and_macos(self) -> None:
        win_arp = """
Interface: 192.168.1.50 --- 0xc
  Internet Address      Physical Address      Type
  192.168.1.1           00-11-22-33-44-55     dynamic
  192.168.1.76          ee-07-2d-90-75-be     dynamic
  192.168.1.255         ff-ff-ff-ff-ff-ff     static
"""
        w_devs = parse_arp_a(
            win_arp, local_ip="192.168.1.50", gateway_ip="192.168.1.1", phone_ips={"192.168.1.76"}
        )
        self.assertEqual([d.ip for d in w_devs], ["192.168.1.1", "192.168.1.50", "192.168.1.76"])
        self.assertEqual(w_devs[0].mac, "00:11:22:33:44:55")
        self.assertEqual(w_devs[2].role, "ADB Phone")

        mac_arp = """
? (192.168.1.1) at 0:11:22:33:44:55 on en0 ifscope [ethernet]
? (192.168.1.88) at aa:bb:cc:dd:ee:0f on en0 ifscope [ethernet]
"""
        m_devs = parse_arp_a(mac_arp, gateway_ip="192.168.1.1")
        self.assertEqual(len(m_devs), 2)
        self.assertEqual(m_devs[0].mac, "00:11:22:33:44:55")
        self.assertEqual(m_devs[0].interface, "en0")

    def test_sticker_builders(self) -> None:
        nic = NetworkCardInfo(
            chipset="Intel Corporation Wireless 8265",
            pci_id="8086:24fd",
            driver="iwlwifi",
            band="2.4 GHz",
            channel=7,
            freq_mhz=2442,
            channel_width="40 MHz",
            monitor_mode_supported=True,
            csi_capable=False,
        )
        l_stickers = build_laptop_stickers(nic)
        texts = [s.text for s in l_stickers]
        self.assertTrue(any("Intel Wireless 8265" in t for t in texts))
        self.assertIn("iwlwifi", texts)
        self.assertIn("Monitor OK", texts)
        self.assertIn("RSSI Tier (No CSI)", texts)

        phone = PhoneHardwareInfo(
            serial="192.168.100.76:5555",
            transport="tcp",
            brand="TECNO",
            model="TECNO CM6",
            android_version="16",
            soc="mt6789",
        )
        p_stickers = build_phone_stickers(phone)
        p_texts = [s.text for s in p_stickers]
        self.assertIn("TECNO CM6", p_texts)
        self.assertIn("Android 16", p_texts)
        self.assertIn("mt6789", p_texts)
        self.assertIn("ADB Wi-Fi", p_texts)

    def test_evaluate_chipset_verdict_tiers(self) -> None:
        # 1. CSI-ready chipset (Intel AX210)
        csi_card = NetworkCardInfo(
            interface="wlp2s0",
            chipset="Intel Corporation Wi-Fi 6E AX210",
            driver="iwlwifi",
            csi_capable=True,
            monitor_mode_supported=True,
        )
        v_csi = evaluate_chipset_verdict(csi_card)
        self.assertEqual(v_csi.tier, "csi_ready")
        self.assertTrue(v_csi.compatible_for_rssi)
        self.assertTrue(v_csi.compatible_for_csi)
        self.assertEqual(v_csi.alert_variant, "success")

        # 2. RSSI-only chipset (Intel 8265)
        rssi_card = NetworkCardInfo(
            interface="wlp2s0",
            chipset="Intel Corporation Wireless 8265",
            driver="iwlwifi",
            csi_capable=False,
            monitor_mode_supported=True,
        )
        v_rssi = evaluate_chipset_verdict(rssi_card)
        self.assertEqual(v_rssi.tier, "rssi_supported")
        self.assertTrue(v_rssi.compatible_for_rssi)
        self.assertFalse(v_rssi.compatible_for_csi)
        self.assertIn("ESP32-S3", v_rssi.upgrade_hint)

        # 3. No Wi-Fi adapter (e.g. Ethernet-only desktop)
        no_wifi = NetworkCardInfo(interface="eth0", chipset="Realtek PCIe GbE Ethernet", driver="r8169")
        v_none = evaluate_chipset_verdict(no_wifi)
        self.assertEqual(v_none.tier, "unsupported")
        self.assertFalse(v_none.compatible_for_rssi)
        self.assertEqual(v_none.alert_variant, "warning")


if __name__ == "__main__":
    unittest.main()
