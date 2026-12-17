# Passive 10 Hz Monitor Mode & Unconnected AP Watcher

Sniff Sniff supports two ways to sense motion across Wi-Fi routers **you are not connected to** (no Wi-Fi password required):

---

## 1. Non-Root Unconnected Multi-AP Watcher (`ap_watcher.py`)

Available directly inside the live Web Dashboard (zero root, keeps your internet connected):
1. Click **Scan Nearby APs** in the dashboard.
2. Click **Watch** on up to 8 neighboring routers.
3. `MultiApWatcher` polls nearby AP beacons every ~4 seconds via `nmcli` / Android `cmd wifi list-scan-results`, runs a dedicated `AdaptiveMotionDetector` (`WATCHLIST_PROFILE`) per BSSID, and streams live updates via SSE `watchlist` events.
4. On the **2D Room RF Vision Grid**, watched APs render as dashed Fresnel corridors anchored to your **Laptop** node (the physical receiver sensing them).

---

## 2. High-Rate 10 Hz Passive 802.11 Radiotap Sniffer (`monitor_beacon.py`)

For Linux adapters that support monitor mode (shown as `Monitor OK` in `./sniff doctor`), you can capture raw 802.11 Beacon and Probe Response frames at ~10 Hz per router across **every** AP on a channel:

```bash
sudo ./sniff monitor --channel 7 --max-routers 15
```

### How It Works (Zero `scapy` / `libpcap` Dependencies)
- Opens a raw Linux `AF_PACKET` (`ETH_P_ALL`) socket directly in Python.
- Parses the binary **Radiotap header** (bitmask presence flags, alignment padding, channel frequency, and signed `int8` antenna signal `dBm`).
- Parses 802.11 Management Beacon (`subtype 8`) & Probe Response (`subtype 5`) frames to extract transmitter BSSID and SSID IE (`tag 0`).
- Wraps interface mode changes inside **`MonitorInterfaceGuard`**, which registers `SIGINT`/`SIGTERM` handlers to automatically restore `managed` mode and bring your normal Wi-Fi back up on exit.

> **Tip:** If you use a dedicated USB Wi-Fi dongle (`--interface wlan1`), your laptop keeps its main Wi-Fi (`wlp2s0`) online uninterrupted while `wlan1` sniffs passively.
