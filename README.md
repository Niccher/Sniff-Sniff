# Sniff Sniff

Local-first, zero-dependency Python 3.12 toolkit that turns Wi-Fi signal strength (**RSSI**) from a **standalone laptop** (Linux, Windows, or macOS), a **standalone Android phone (ADB)**, or a **hybrid laptop + phone array** into a self-sustaining single-page Bootstrap 5 live RF motion and network monitor.

## One-Command Quickstart (No `pip` or Virtualenv Needed)

Clone the repository and run `./sniff` (or `python3 sniff`) directly:

```bash
# Auto mode: live web dashboard on LAN (Laptop + Phone if connected, else Laptop-only)
./sniff

# Standalone Laptop-only web dashboard (127.0.0.1:8765, zero ADB required)
./sniff laptop

# Standalone Phone-only web dashboard over ADB (0.0.0.0:8765)
./sniff phone

# Dual Laptop + Phone web dashboard (accessible on laptop & phone browsers)
./sniff hybrid

# Hardware, ADB, LAN IP, and firewall readiness check
./sniff doctor

# Scan your LAN /24 subnet for TCP ADB phones and auto-connect
./sniff find-phone

# Scan nearby 2.4/5 GHz Wi-Fi access points
./sniff scan

# (Optional Linux sudo lab mode) Passive ~10 Hz 802.11 Radiotap beacon sniffer on Channel 7
sudo ./sniff monitor --channel 7

# Terminal-only ANSI sparkline monitor
./sniff cli --mode auto

# Replay a saved CSV session in the web dashboard
./sniff replay logs/rssi_YYYYMMDD_HHMMSS.csv --web

# Run the entire automated test suite
./sniff test
```

*(You can also run via `PYTHONPATH=src python3 -m sniff_sniff ...` or install globally with `pip install -e .` to use `sniff-sniff`.)*

## Highlights
* **100% Offline Single-Page Bootstrap 5 + Bootstrap Icons UI:** All assets are vendored locally—works on an isolated LAN with zero CDN dependency.
* **Live View Toggle (`All` / `Laptop Only` / `Phone Only`):** Filter the waveform, RF Link Map, heatmap strip, and cards instantly without restarting.
* **Hardware Stickers & Tooltips:** Chipset, driver, band/channel/width, monitor/CSI tier on the Laptop card; model, Android version, SoC, and ADB USB/Wi-Fi transport on the Phone card.
* **Visual RF Link Map & Custom Room Names:** Pulsing Router → Receiver links with inline editable room labels saved in `localStorage`.
* **Offline SVG QR Code & PNG Export:** Point your phone camera at the Phone Access modal to open the dashboard instantly, or export any live/replayed chart as a PNG image.
* **Network Card, LAN Devices & Nearby APs:** Inspect local NIC specs (with wired Ethernet default-route fallback), discover LAN hosts (`ip neigh` / `arp -a`), and spot co-channel Wi-Fi neighbors.
* **In-App Documentation Hub (`/docs`) & Quick Docs Drawer:** Offline documentation rendered directly from `README.md`, `docs/*.md`, and `CHANGELOG.md`, plus a live footer displaying app version, API version, Git commit hash, and commit date.
* **Optional Motion Alerts:** Browser Notifications toggle, Web Audio beep tripwire, and CLI `--notify` (`notify-send`) or `--webhook <url>` with cooldown debounce.

## Requirements
* **Python:** `3.12+` (standard library only — zero runtime third-party packages).
* **Linux:** `iw` (or `/proc/net/wireless`), `ip` (`iproute2`), optional `lspci` and `nmcli`.
* **Windows / macOS:** Uses `netsh wlan` / `wdutil` / `system_profiler` and `arp -a`.
* **Optional (Phone / Hybrid Modes):** `adb` (`android-tools-adb`) + an Android phone with USB or Wireless Debugging enabled.

## Documentation
* [Architecture & API Reference](docs/architecture.md)
* [Troubleshooting (Wireless ADB, UFW Firewall, Tuning)](docs/troubleshooting.md)
* [Changelog](CHANGELOG.md)

## Disclaimer
Sniff Sniff is designed strictly for passive/connected RF signal experimentation and motion sensing on your own hardware and networks. Consumer RSSI sensing detects coarse movement across signal paths (~1 dBm resolution) and is not a camera or raw CSI imaging system.
