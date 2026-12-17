# ESP32-S3 CSI Wi-Fi Camera Plugin Guide

Upgrade from 1-dBm RSSI sensing to **true 52–64 subcarrier Channel State Information (CSI)** at `50–100 Hz` by plugging in an inexpensive **ESP32-S3** board (~\$8)—with zero third-party Python dependencies.

---

## 1. Quick Launch

### Option A: Stream CSI over Wi-Fi UDP (Recommended)
```bash
./sniff run --lan --esp32-udp 5566
```
Your ESP32-S3 sends either standard Espressif `CSI_DATA,...` CSV lines or compact JSON UDP packets to `<LAPTOP_IP>:5566`:
```json
{"mac": "4c:f9:5d:c3:2b:34", "rssi": -44, "channel": 7, "csi": [12, -5, 18, 9, -4, 15]}
```

### Option B: Stream CSI over USB Serial (Linux/macOS, Zero `pyserial`)
Flash Espressif's official `esp-csi` (`csi_recv_router`) example onto an ESP32-S3, plug it into USB, and run:
```bash
./sniff run --lan --esp32-serial /dev/ttyUSB0
```
`src/sniff_sniff/sensors/esp32_csi.py` automatically configures `115200` baud 8N1 using stdlib `termios`—no `pyserial` install needed.

---

## 2. Frame Parsing & Amplitude Computation

`parse_esp32_csi_line()` accepts both formats and runs `compute_iq_amplitudes()`:
- Converts interleaved `[imag0, real0, imag1, real1, ...]` integers into subcarrier magnitudes: $A_k = \sqrt{\text{real}_k^2 + \text{imag}_k^2}$.
- Computes per-frame `mean_amplitude`, `amplitude_std`, and `subcarrier_count` on `Esp32CsiFrame`.
- Publishes `Sample` telemetry into `RoomFusionEngine` using `ESP32_CSI_PROFILE` (`delta_enter=2.0 dB`, `std_enter=1.0 dB`).
- Elevates the dashboard **Chipset Compatibility Verdict** banner to **`CSI & RSSI Ready (ESP32-S3 Live)`**.
