# Setup and Run Guide

This operator guide walks through starting **Sniff Sniff** on a fresh machine, opening the live dashboard on your laptop and phone, and running it as a portable bundle or background service.

---

## 1. Preflight Hardware Check

Before launching, run the built-in doctor to check your Wi-Fi chipset verdict, ADB phone visibility, LAN IP, and firewall command:

```bash
./sniff doctor
```

Look for the **Sensing verdict** line:
- **`CSI & RSSI Ready`** — Raw CSI capable or ESP32-S3 attached.
- **`RSSI Ready · No Raw CSI`** — Standard Wi-Fi adapter (e.g., Intel Wireless-AC 8265); ready out-of-the-box for room motion, presence, and 2D Fresnel corridor vision.
- **`No Wi-Fi Sensing Card`** — Wired desktop; Sniff Sniff will still boot in `standby` or `phone` mode so you can attach an Android phone over ADB or replay saved CSV sessions.

---

## 2. Launching the Live Web Dashboard

### Recommended (Auto Mode on LAN + Browser Auto-Open)
```bash
./sniff run --lan --open
```
- Automatically attaches your laptop Wi-Fi adapter and any online USB/Wi-Fi ADB phone (running a fast ~1.5s `/24` LAN ADB probe if no phone is connected yet).
- If port `8765` is busy, automatically binds the next available port (`8766–8780`).

### Mode Shortcuts
| Command | Bind Address | Sensors Attached |
|---|---|---|
| `./sniff` | `0.0.0.0:8765` | Auto (Laptop + auto-discovered Phone, or standby) |
| `./sniff laptop` | `127.0.0.1:8765` | Laptop Wi-Fi only (loopback-safe, zero ADB) |
| `./sniff phone` | `0.0.0.0:8765` | Android Phone over ADB only |
| `./sniff hybrid` | `0.0.0.0:8765` | Dual-path Laptop + Phone |
| `./sniff cli --mode auto` | None (terminal) | Live ANSI sparkline dashboard + scrolling event ticker |

---

## 3. Opening the Dashboard on Your Phone

1. Ensure your laptop and phone are on the same home Wi-Fi network.
2. On Linux with UFW enabled, allow only your local subnet:
   ```bash
   sudo ufw allow from <YOUR_SUBNET> to any port 8765 proto tcp
   ```
3. Click **Phone Access** in the top bar of the laptop dashboard and scan the **offline SVG QR code** with your phone camera, or browse directly to `http://<LAPTOP_LAN_IP>:8765`.
4. To attach your phone as a live RF sensor without restarting, click **Scan LAN & Attach Phone** inside the same modal.

---

## 4. Portable Single-File `.pyz` & Linux Background Service

### Build and Run Portable `.pyz`
```bash
./sniff build-pyz
python3 dist/sniff-sniff.pyz run --lan --open
```

### Install Desktop App Launcher & User Service (Linux, No Root Required)
```bash
# Preview generated files first
./sniff install-service --desktop --systemd --dry-run

# Install ~/.local/share/applications/sniff-sniff.desktop and enable user service
./sniff install-service --desktop --systemd

# Remove cleanly anytime
./sniff uninstall-service
```

---

## 5. Offline Replay of Recorded Sessions

Every live run saves rotating CSV traces under `logs/rssi_<timestamp>.csv` (unless `--no-log` is passed). Replay any trace in the browser or terminal:

```bash
./sniff replay logs/rssi_20261217_120000.csv --web --speed 2.0 --loop
./sniff replay logs/rssi_20261217_120000.csv --speed 3.0 --no-clear
```
