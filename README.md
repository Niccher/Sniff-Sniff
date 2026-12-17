# Sniff Sniff

Local-first, zero-dependency Python 3.12 toolkit that turns Wi-Fi signal strength (**RSSI**) from a **standalone Linux laptop**, a **standalone Android phone (ADB)**, or a **hybrid laptop + phone array** into a single-page Bootstrap 5 live RF motion and network monitor for desktop and mobile browsers.

## Features
* **Four Operating Modes:**
  * `--mode laptop` — Standalone Linux Wi-Fi sensing (no phone or ADB required).
  * `--mode phone` — Standalone Android phone sensing over USB or Wi-Fi ADB.
  * `--mode hybrid` — Simultaneous Laptop + Android Phone dual-path monitoring.
  * `--mode auto` *(default)* — Uses Laptop + connected ADB phone(s), degrading cleanly to laptop-only if no phone is attached.
* **Single-Page Bootstrap 5 + Bootstrap Icons Dashboard (100% Offline LAN):**
  * **Live View Filter:** Switch instantaneously between **All**, **Laptop Only**, and **Phone Only** without restarting.
  * **Hardware Stickers with Tooltips:** Chipset, driver, band/channel/width, monitor/CSI tier on the Laptop card; Model, Android version, SoC, and ADB USB/Wi-Fi transport on the Phone card.
  * **Live Waveform & Activity Strip:** Scrolling HTML5 `<canvas>` with adaptive baselines, red motion bands, violet experiment markers, and a recent activity heatmap strip.
  * **Network Card & LAN Device Panels:** Inspect your local Wi-Fi adapter (MAC, IPv4, gateway, TX/RX bitrates, TX retries), view/scan available hosts on your LAN (`ip neigh` + optional `/24` sweep), and scan nearby Wi-Fi APs with co-channel overlap warnings.
  * **Deep-Dive Bootstrap Modals:** Full NIC hardware specs + UFW firewall helper, Phone Quick-Connect & ADB list, Deep Sensor Telemetry, Drop Experiment Marker, and Saved CSV Session Replay.
* **Adaptive DSP:** Median baseline + hysteresis cooldown + AP BSSID roam reset + automatic plateau settle recalibration.

## Requirements
* **OS:** Linux (with `iw` or `/proc/net/wireless` for live laptop sensing; offline `replay` works cross-platform).
* **Python:** `3.12+` (standard library only — zero `pip` runtime dependencies).
* **Optional (Phone / Hybrid Modes):** `adb` (`sudo apt install android-tools-adb`) and an Android device with USB or Wireless Debugging enabled.

## Quickstart

Run directly from the repository with `PYTHONPATH=src` (zero installs needed) or install editable (`pip install -e .`).

### 1. Check hardware & readiness
```bash
PYTHONPATH=src python3 -m sniff_sniff doctor
```

### 2. Launch the Single-Page Web Dashboard
```bash
# Standalone Laptop Mode (binds http://127.0.0.1:8765)
PYTHONPATH=src python3 -m sniff_sniff run --mode laptop

# Standalone Phone-Only Mode via ADB (binds 0.0.0.0:8765 for desktop & phone browsers)
PYTHONPATH=src python3 -m sniff_sniff run --mode phone

# Hybrid Mode (Laptop + Phone, accessible on laptop localhost:8765 & phone http://<LAN_IP>:8765)
PYTHONPATH=src python3 -m sniff_sniff run --mode hybrid

# Auto Mode with LAN access enabled
PYTHONPATH=src python3 -m sniff_sniff run --lan
```

### 3. Terminal CLI, Nearby AP Scanner & Offline Replay
```bash
# Terminal-only sparkline monitor
PYTHONPATH=src python3 -m sniff_sniff cli --mode auto

# Scan nearby 2.4/5 GHz APs from laptop and/or phone
PYTHONPATH=src python3 -m sniff_sniff scan

# Replay a saved CSV session in the web dashboard
PYTHONPATH=src python3 -m sniff_sniff replay logs/rssi_YYYYMMDD_HHMMSS.csv --web
```

## Running Tests
```bash
python3 -m unittest discover -s tests -v
```

## Documentation
* [Architecture & API Reference](docs/architecture.md)
* [Troubleshooting (Wireless ADB, UFW Firewall, Tuning)](docs/troubleshooting.md)

## Disclaimer
Sniff Sniff is designed strictly for passive/connected RF signal experimentation and motion sensing on your own hardware and networks. Consumer RSSI sensing detects coarse movement across signal paths (~1 dBm resolution) and is not a camera or raw CSI imaging system.
