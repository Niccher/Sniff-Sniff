# Configuration Reference

Sniff Sniff requires zero config files to start. All runtime parameters are controlled via CLI flags, live Web UI controls (`POST /api/config`), and standard environment conventions (`NO_COLOR`).

---

## 1. CLI Flags (`./sniff run` & `./sniff cli`)

| Flag | Default | Range / Choices | Purpose |
|---|---|---|---|
| `--mode` | `auto` | `auto`, `laptop`, `phone`, `hybrid` | Receiver selection mode (`auto` gracefully falls back to `standby` if no hardware is ready). |
| `--interface` | auto-detect | Valid NIC name | Explicit Linux/Windows/macOS wireless interface (e.g., `wlp2s0`, `wlan1`, `Wi-Fi`, `en0`). |
| `--adb-target` | auto-detect | Repeatable serial/`ip:port` | Explicit Android ADB device(s) to monitor. |
| `--adb-all` | `false` | boolean | Attach all online ADB devices simultaneously instead of only the first. |
| `--no-adb-discover` | `false` | boolean | Skip active `/24` LAN TCP:5555 probing on startup (recommended on office/public Wi-Fi). |
| `--adb-ports` | `5555` | Comma-separated ints | TCP ports probed during LAN ADB discovery. |
| `--interval` | `0.30` | `>= 0.1` s | Sensor polling & SSE tick cadence (~3.3 Hz default). |
| `--host` / `--port` | `127.0.0.1` / `8765` | IP / `1–65535` | HTTP bind host and port (`--lan`, `hybrid`, and `phone` default to `0.0.0.0`). |
| `--lan` | `false` | boolean | Bind `0.0.0.0` so phones on your LAN can open the web UI. |
| `--open` | `false` | boolean | Open the dashboard automatically in the default desktop browser. |
| `--delta-thresh` | profile (`2.5`) | `0.5–20.0` dB | Override `delta_enter` RSSI shift threshold across all receivers. |
| `--std-thresh` | profile (`1.2`) | `0.2–10.0` dB | Override `std_enter` rolling jitter threshold across all receivers. |
| `--occupancy-hold` | `120.0` | `15–3600` s | Hold duration for **Occupied / Quiet** after motion before displaying **Clear / Likely Empty**. |
| `--log-dir` / `--no-log` | `logs/` / `false` | Path / boolean | Directory for rotating CSV traces and app logs, or disable disk logging. |
| `--no-ping` | `false` | boolean | Disable gentle gateway keepalive pings used to keep Wi-Fi RSSI fresh. |
| `--notify` | `false` | boolean | Trigger Linux desktop alerts (`notify-send`) on motion start. |
| `--webhook` | unset | `http(s)://...` | POST JSON payload to a local webhook on motion transitions. |
| `--alert-cooldown` | `15.0` | seconds | Debounce window between desktop/webhook alerts. |
| `--log-level` / `-v` / `-q` | `info` | `debug`, `info`, `warning`, `error` | Application log verbosity (`-v` = `debug`, `-q` = `warning`). |
| `--log-json` / `--log-http` | `false` | boolean | Emit structured JSON Lines logs / enable per-request HTTP access logs. |
| `--no-color` / `--force-color` | auto TTY | boolean | Disable or force ANSI terminal colors (also honors `NO_COLOR=1`). |
| `--esp32-udp` / `--esp32-serial` | unset | Port / device path | Attach live ESP32-S3 CSI sensor over UDP or serial (`termios`). |

---

## 2. Default Receiver DSP Profiles

Defined in `src/sniff_sniff/config.py`:

| Profile | Warmup | Enter (`Δ` / `σ`) | Exit (`Δ` / `σ` + Hold) | Auto-Settle | Stale Timeout |
|---|---|---|---|---|---|
| `LAPTOP_PROFILE` | 8 samples | `2.5` / `1.2` dB | `1.5` / `0.8` dB (`1.0s`) | `σ ≤ 0.45` for `4.0s` | `4.5s` |
| `ANDROID_ADB_PROFILE` | 6 samples | `2.5` / `1.2` dB | `1.5` / `0.8` dB (`1.2s`) | `σ ≤ 0.45` for `6.5s` | `6.0s` |
| `WATCHLIST_PROFILE` | 3 sweeps | `3.0` / `1.5` dB | `1.8` / `0.9` dB (`4.0s`) | `σ ≤ 0.60` for `16.0s` | `20.0s` |
| `ESP32_CSI_PROFILE` | 10 frames | `2.0` / `1.0` dB | `1.2` / `0.6` dB (`1.0s`) | `σ ≤ 0.40` for `4.0s` | `5.0s` |

---

## 3. Browser-Local Preferences (`localStorage`)

| Key | Values | Purpose |
|---|---|---|
| `sniff_theme_v1` | `"dark"` \| `"light"` | Synchronizes Dark/Light theme across `/` and `/docs`. |
| `sniff_label_mode_v1` | `"plain"` \| `"tech"` | Chooses Plain Presence Labels vs. Raw RF Tech DSP Labels. |
| `sniff_room_layout_v1` | JSON `{nodeId: {x, y}}` | Persists dragged node coordinates on the 2D Room Grid. |
| `sniff_custom_labels_v1` | JSON `{nodeId: "Zone Name"}` | Persists double-clicked / renamed zone labels (Router, Laptop, Phone, Watched APs). |
