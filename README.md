# Sniff Sniff

Local-first, zero-dependency Python 3.12 toolkit that turns Wi-Fi signal strength (**RSSI**) from a **standalone Linux laptop**—or a **hybrid laptop + Android phone (ADB) array**—into a live RF motion monitor with real-time desktop and mobile web graphs.

## Features
* **Standalone Laptop Mode (`--mode laptop`):** Runs with no phone or ADB required, reading live RSSI from your Linux Wi-Fi interface (`iw` with automatic `/proc/net/wireless` fallback).
* **Hybrid Laptop + Phone Mode (`--mode hybrid` / `--mode auto`):** Streams live RSSI from both your laptop and one or more Android phones over USB or Wireless ADB simultaneously, degrading cleanly to laptop-only if the phone disconnects.
* **Live Desktop & Mobile Web Dashboard:** Real-time HTML5 `<canvas>` waveforms, adaptive baselines, shaded `MOTION` bands, sensitivity sliders, audio tripwire beep, and saved CSV replay—works completely offline on your home LAN with zero third-party packages.
* **Adaptive DSP:** Median baseline + hysteresis + AP BSSID roam detection + automatic plateau settle recalibration.
* **Hardware Doctor & Nearby AP Scanner:** `doctor` checks Wi-Fi hardware, ADB devices, LAN IP, and UFW rules; `scan` lists nearby 2.4/5 GHz APs.

## Requirements
* **OS:** Linux (with `iw` or `/proc/net/wireless` for live laptop sensing; offline `replay` works cross-platform).
* **Python:** `3.12+` (standard library only — zero `pip` runtime dependencies).
* **Optional (Hybrid Android Mode):** `adb` (`sudo apt install android-tools-adb`) and an Android phone with USB or Wireless Debugging enabled.

## Quickstart

You can run directly from the repo with `PYTHONPATH=src` (no installation needed) or install editable (`pip install -e .`).

### 1. Check your hardware & readiness
```bash
PYTHONPATH=src python3 -m sniff_sniff doctor
```

### 2. Standalone Laptop Mode (no phone needed)
```bash
# Live web dashboard on http://127.0.0.1:8765
PYTHONPATH=src python3 -m sniff_sniff run --mode laptop

# Or terminal-only sparkline monitor
PYTHONPATH=src python3 -m sniff_sniff cli --mode laptop
```

### 3. Hybrid Mode (Laptop + Android Phone over ADB)
Connect your phone via USB or Wi-Fi ADB (`adb connect <PHONE_IP>:<PORT>`), then start the LAN-accessible dashboard:

```bash
# Binds 0.0.0.0:8765 so both laptop (localhost:8765) and phone (http://<LAPTOP_IP>:8765) can view graphs
PYTHONPATH=src python3 -m sniff_sniff run --mode hybrid

# Auto mode: uses phone(s) if connected, otherwise falls back cleanly to laptop-only
PYTHONPATH=src python3 -m sniff_sniff run --lan
```

### 4. Scan Nearby APs & Replay Recorded Logs
```bash
# Scan nearby Wi-Fi networks from laptop and/or connected phone
PYTHONPATH=src python3 -m sniff_sniff scan

# Replay a saved CSV session in the web dashboard
PYTHONPATH=src python3 -m sniff_sniff replay logs/rssi_YYYYMMDD_HHMMSS.csv --web
```

## Running Tests
```bash
python3 -m unittest discover -s tests -v
```

## Documentation
* [Architecture & Extending Sensors](docs/architecture.md)
* [Troubleshooting (Wireless ADB, UFW Firewall, Tuning)](docs/troubleshooting.md)

## Disclaimer
Sniff Sniff is designed strictly for passive/connected RF signal experimentation and motion sensing on your own hardware and networks. Consumer RSSI sensing detects coarse movement across signal paths (~1 dBm resolution) and is not a camera or raw CSI imaging system.
