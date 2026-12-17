# ESP32-S3 CSI Wi-Fi Camera Plugin Guide

When you want to upgrade from 1-dBm RSSI sensing to **true 52–64 subcarrier Channel State Information (CSI)** at `50–100 Hz`, plug in an inexpensive **ESP32-S3** board (~\$8) and stream directly into Sniff Sniff—zero extra Python dependencies required.

## Quick Launch

### Option A: Stream CSI over Wi-Fi UDP (Recommended)
```bash
./sniff run --lan --esp32-udp 5566
```
Your ESP32-S3 sends either standard Espressif `CSI_DATA,...` lines or compact JSON packets to `<LAPTOP_IP>:5566`:
```json
{"mac": "4c:f9:5d:c3:2b:34", "rssi": -44, "channel": 7, "csi": [12, -5, 18, 9, -4, 15]}
```

### Option B: Stream CSI over USB Serial (Linux/macOS, Zero `pyserial`)
Flash Espressif's official `esp-csi` (`csi_recv_router`) example onto an ESP32-S3, plug it into USB, and run:
```bash
./sniff run --lan --esp32-serial /dev/ttyUSB0
```
Sniff Sniff automatically configures 115200 baud via stdlib `termios`, parses the interleaved `[I, Q]` subcarrier pairs into amplitudes (`sqrt(I^2 + Q^2)`), and upgrades the dashboard Chipset Verdict banner to **`CSI & RSSI Ready (ESP32-S3 Live)`**.
