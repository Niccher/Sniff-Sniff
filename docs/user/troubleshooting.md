# Troubleshooting & Tuning Guide

Solutions for the most common setup, networking, Android ADB, and signal-tuning issues.

---

## 1. Connecting an Android Phone Over Wi-Fi (ADB)

### Android 11+ (Wireless Debugging)
1. On your phone: **Settings → Developer options → Wireless debugging** → toggle **ON**, then tap **Wireless debugging**.
2. First time only: tap **Pair device with pairing code** and run on your laptop:
   ```bash
   adb pair <PHONE_IP>:<PAIR_PORT>
   ```
3. Connect using the main Wireless debugging port (or run `./sniff find-phone`):
   ```bash
   adb connect <PHONE_IP>:<CONNECT_PORT>
   adb devices -l
   ```

### Classic TCP Mode (Port `5555`)
If you connected once via USB and ran `adb tcpip 5555`, Sniff Sniff's automatic `/24` LAN scanner (`./sniff` or `./sniff find-phone`) will find and reconnect your phone automatically:
```bash
./sniff find-phone
```
Or attach it live while the dashboard is already running via **Phone Access → Scan LAN & Attach Phone**.

---

## 2. Phone Browser Can't Open `http://<LAPTOP_IP>:8765`

1. Make sure you started Sniff Sniff with LAN binding (`./sniff`, `./sniff run --lan`, `./sniff hybrid`, or `./sniff phone`). Standalone `./sniff laptop` binds `127.0.0.1` intentionally.
2. Check your Linux firewall (`ufw` / `firewalld`). Run `./sniff doctor` to print the exact subnet-scoped rule, e.g.:
   ```bash
   sudo ufw allow from 192.168.100.0/24 to any port 8765 proto tcp
   ```
3. Verify both devices share the same Wi-Fi subnet and that router **AP / Client Isolation** is disabled.

---

## 3. Phone RSSI Updates Slowly (Every 2–3 Seconds)

Android's Wi-Fi HAL caches RSSI values to conserve battery:
- Keep the phone screen awake or plugged into power during monitoring sessions.
- Keep keepalive pings enabled (default; do not pass `--no-ping`).
- For nearby AP scans (`./sniff scan` or Watched APs), enable **Developer options → Disable Wi-Fi scan throttling**.

---

## 4. False Motion Alarms or Missed Movement

- **Too many false triggers:** Check the **Live Noise vs. Trigger Margin** gauge and **Nearby Wi-Fi Networks** for **Co-Channel** neighbor congestion. Raise **Delta Δ** (e.g., `3.0–4.0 dB`) and **Jitter σ** (`1.5 dB`).
- **Missing subtle movement:** Lower **Delta Δ** to `2.0 dB` and ensure your walking path crosses directly through the Fresnel zone between router and receiver.
- **Moved the phone or opened a door:** Wait ~4–7 seconds for automatic plateau recalibration (`RECALIBRATED` event), or click **Recalibrate** in the dashboard.

---

## 5. Wi-Fi Stayed in Monitor Mode After `sudo ./sniff monitor`

`MonitorInterfaceGuard` restores managed mode automatically on `Ctrl+C` (`SIGINT`), `SIGTERM`, and normal exit. If the process was terminated with `SIGKILL` (`kill -9`), restore Wi-Fi manually:
```bash
sudo ip link set wlp2s0 down
sudo iw dev wlp2s0 set type managed
sudo ip link set wlp2s0 up
sudo systemctl restart NetworkManager
```
See [Service & Wi-Fi Recovery Runbook](../runbooks/service-operations.md) for full steps.
