# Laptop Wi-Fi Sensor Handbook

`src/sniff_sniff/sensors/laptop.py` implements `LaptopWifiSensor(BaseSensor)` for live local wireless RSSI sampling across Linux, Windows, and macOS.

---

## 1. Platform Backends

| OS | Primary Signal Reader | Fallback Reader | Keepalive Traffic |
|---|---|---|---|
| **Linux** *(primary)* | `iw dev <iface> link` (RSSI, SSID, BSSID, freq, TX/RX bitrate) | `/proc/net/wireless` | Gentle `ping -i 0.5 <gateway>` (auto-killed on stop; disable with `--no-ping`) |
| **Windows** | `netsh wlan show interfaces` (`Signal %` mapped to dBm) | — | OS link beacons |
| **macOS** | `wdutil info` | `system_profiler SPAirPortDataType` | OS link beacons |

---

## 2. Automatic Linux Interface Failover

If you plug in an external USB Wi-Fi dongle (`wlan1`) or drop your built-in NIC mid-session, `LaptopWifiSensor._try_failover_interface()` kicks in automatically after 4 consecutive unreadable polls:
1. Re-scans `discover_wireless_interfaces()` (`iw dev` + `/sys/class/net/*/wireless`).
2. Tests any other available wireless interface via `_poll_linux()`.
3. On first valid sample, updates `self.interface`, `self.label`, logs `Auto-switched Wi-Fi interface: wlp2s0 -> wlan1`, and keeps streaming with zero restart.

---

## 3. Hardware Stickers & Chipset Compatibility Verdict

`src/sniff_sniff/network_info.py` inspects `lspci`, `iw phy`, `/sys/class/net/<iface>`, and `ip route` to produce:
- **Stickers:** Chipset model (e.g., `Intel Wireless 8265`), kernel driver (`iwlwifi`), band/channel (`2.4 GHz · Ch 7`), and `Monitor OK` badge.
- **`SensingVerdict`:**
  - `csi_ready`: Intel AX200/AX210/5300/Atheros CSI hardware or live ESP32-S3 attached.
  - `rssi_only`: Standard Wi-Fi card ready immediately for RSSI room vision (`alert-info`).
  - `no_wifi`: Wired-only host (falls back gracefully to `standby` or `--mode phone` with default-route Ethernet LAN discovery).
