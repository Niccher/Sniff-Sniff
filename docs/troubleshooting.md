# Troubleshooting & Tuning Guide

## 1. Connecting an Android Phone Over Wi-Fi (ADB)

### Android 11+ (Wireless Debugging)
1. On your phone: **Settings → Developer options → Wireless debugging** → toggle **ON**, then tap **Wireless debugging**.
2. First time only: tap **Pair device with pairing code** and run on your laptop:
   ```bash
   adb pair <PHONE_IP>:<PAIR_PORT>
   ```
3. Connect using the main Wireless debugging port:
   ```bash
   adb connect <PHONE_IP>:<CONNECT_PORT>
   adb devices -l
   ```

### Classic TCP Mode (Port `5555`)
If you connected once via USB and ran `adb tcpip 5555`, reconnect anytime over Wi-Fi with:
```bash
adb connect <PHONE_IP>:5555
```

## 2. Phone Browser Can't Open `http://<LAPTOP_IP>:8765`

1. Make sure you started Sniff Sniff with `--lan` or `--mode hybrid` (standalone `--mode laptop` binds `127.0.0.1` for safety):
   ```bash
   PYTHONPATH=src python3 -m sniff_sniff run --mode laptop --lan
   ```
2. Check your Linux firewall (`ufw` / `firewalld`). Run `PYTHONPATH=src python3 -m sniff_sniff doctor` to get the exact LAN-scoped rule for your subnet, e.g.:
   ```bash
   sudo ufw allow from 192.168.100.0/24 to any port 8765 proto tcp
   ```
3. Verify both devices are on the same Wi-Fi subnet and that router **AP / Client Isolation** is disabled.

## 3. Phone RSSI Updates Slowly (Every 2–3 Seconds)

Android's Wi-Fi HAL caches RSSI values to save battery. To improve responsiveness:
* Keep the phone screen awake or plugged into power during testing.
* Keep keepalive pings enabled (default; don't pass `--no-ping`).
* For AP scans (`sniff-sniff scan`), enable **Developer options → Disable Wi-Fi scan throttling**.

## 4. Tuning Sensitivity (False Alarms vs. Missed Motion)

* **Too many false triggers:** Increase `--delta-thresh` (e.g., `3.5`) and `--std-thresh` (e.g., `1.5`), or adjust the sliders live in the web dashboard.
* **Missing subtle movement:** Lower `--delta-thresh` to `2.0` and place the receiver so your walking path crosses directly between the router and the laptop/phone (the Fresnel zone).
* **Moved the phone or opened a door:** Wait ~4–7 seconds for automatic plateau recalibration, or tap **Recalibrate Baseline** in the dashboard.
