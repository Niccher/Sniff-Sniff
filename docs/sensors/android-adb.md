# Android Phone Sensor Handbook (ADB)

`src/sniff_sniff/sensors/android_adb.py` and `src/sniff_sniff/sensors/adb_discover.py` turn any Android phone on your Wi-Fi network into a second independent RF receiver—**with zero APK installation and no root required**.

---

## 1. Persistent Single-Shell Streaming

Spawning a new `adb shell` process every 300 ms causes high CPU usage and jitter. Instead, `AndroidAdbSensor` opens **one persistent `adb -s <target> shell`** process executing an inline polling loop (`cmd wifi status` with `dumpsys wifi` fallback):
- Captures RSSI (`dBm`), BSSID, SSID, frequency, and TX/RX link speed.
- Starts an optional background ping to the gateway inside the remote shell and registers a `trap` to terminate the ping cleanly when the shell closes.
- Reconnects automatically with exponential backoff (`2s → 15s`) if Wi-Fi drops momentarily.

---

## 2. 3-Stage LAN Auto-Discovery (`adb_discover.py`)

When running `./sniff`, `./sniff find-phone`, or clicking **Scan LAN & Attach Phone** (`POST /api/adb/discover`):
1. **Stage 1:** Checks already-connected USB and TCP devices via `adb devices -l`.
2. **Stage 2:** Checks Android 11+ Wireless Debugging mDNS broadcasts via `adb mdns services`.
3. **Stage 3:** Launches a **64-worker parallel TCP probe** across your local `/24` subnet on port `5555` (~1.5s total) and runs `adb connect <ip>:5555` on any open target.

Opt out on office or public Wi-Fi with `--no-adb-discover`.

---

## 3. Live Zero-Restart Hot-Attach

Calling `POST /api/adb/discover` during a running session:
1. Attaches any newly connected Android device(s) as `AndroidAdbSensor` instances.
2. Registers detectors in `RoomFusionEngine` and inspects phone hardware stickers (`ro.product.model`, Android release, SoC).
3. Rolls `SessionLogger` onto a clean `*_part2.csv` with the expanded multi-sensor column header.
4. Broadcasts an SSE `topology` event so all open browsers render the new phone card and 2D Room Grid node immediately.
