# Architecture Guide

## Pipeline Overview

```text
RF Receivers                 Processing                     Outputs
────────────                 ──────────                     ───────
LaptopWifiSensor    ──┐
AndroidAdbSensor(s) ──┼──► MonitoringRuntime ──► AdaptiveMotionDetector ──► RoomFusionEngine
CsvReplaySensor     ──┘          │                                              │
                                 ├──► Network Inventory (NIC + LAN + AP Scan)   │
                                 ▼                                              ▼
                           SessionLogger                              SniffHttpServer (SSE + REST)
                           (rotating CSV)                             & Terminal CLI (ANSI sparklines)
```

## Module Responsibilities

| Module | Purpose |
| :--- | :--- |
| `sniff` (root launcher) | Self-sustaining one-command entry script (`./sniff`, `./sniff laptop`, `./sniff phone`, `./sniff hybrid`, `./sniff install-service`, `./sniff build-pyz`, `./sniff test`). |
| `sniff_sniff.versioning` | Single source of truth for `APP_VERSION`, `API_VERSION`, and cached Git commit hash & date (`get_build_info()`). |
| `sniff_sniff.logging_utils` | Accessible wall-clock ANSI/JSONL formatters (`NO_COLOR`-aware), custom `MOTION` level (`25`), rotating file handler, and thread-safe 250-entry ring buffer for `/api/logs`. |
| `sniff_sniff.installer` | Rootless Linux `.desktop` + user `systemd` installer and `zipapp` builder packaging code, vendored assets, and docs into `dist/sniff-sniff.pyz`. |
| `sniff_sniff.alerts` | Non-blocking `MotionNotifier` supporting debounced desktop alerts (`notify-send`) and validated `http(s)` webhooks. |
| `sniff_sniff.config` | Typed `AppConfig`, `RunMode` (`auto`, `laptop`, `phone`, `hybrid`), `DetectorProfile` presets, and input validators. |
| `sniff_sniff.doctor` | Inspects wireless hardware, ADB devices, LAN IP, and UFW rules. |
| `sniff_sniff.network_info` | Inspects local NIC specs (Linux `iw`/`lspci` with wired Ethernet default-route fallback), `SensingVerdict`, Android device properties, hardware stickers, and LAN discovery (`ip neigh` on Linux, `arp -a` on Windows/macOS). |
| `sniff_sniff.sensors.laptop` | Cross-platform laptop Wi-Fi RSSI sensor with automatic Linux wireless interface failover (`wlp2s0` → USB `wlan1`). |
| `sniff_sniff.sensors.esp32_csi` | Zero-dependency ESP32-S3 CSI receiver over UDP (`--esp32-udp`) or Linux `termios` serial (`--esp32-serial`), parsing Espressif `CSI_DATA` CSV and compact JSON frames. |
| `sniff_sniff.web.docs_renderer` | Zero-dependency, HTML-escaped GFM Markdown renderer (with escaped-pipe `\|` table support and `.pyz` `importlib.resources` loading) powering `/docs` and `/api/docs`. |
| `sniff_sniff.sensors.android_adb` | Maintains a single persistent `adb -s <target> shell` stream, cleans up its remote keepalive ping via shell `trap`, and reconnects with exponential backoff (`2s → 15s`). |
| `sniff_sniff.sensors.scanner` | Non-root nearby AP scanner (`nmcli` on Linux + `cmd wifi list-scan-results` on Android) with co-channel overlap detection. |
| `sniff_sniff.sensors.replay` | Deterministic CSV playback sensor supporting both 1-sensor and multi-sensor logs. |
| `sniff_sniff.dsp.detector` | `AdaptiveMotionDetector`: median baseline, rolling jitter (`pstdev`), hysteresis exit cooldown, BSSID roam reset, auto-settle baseline re-locking, and session KPI accumulators. |
| `sniff_sniff.dsp.fusion` | `RoomFusionEngine`: aggregates 1..N detectors into `STILL`, `MOTION`, `MULTI_PATH_MOTION`, `CALIBRATING`, or `OFFLINE`, plus bounded `MotionEvent` and `MARKER` bookmark logs. |
| `sniff_sniff.storage.logger` | Dynamic-column CSV writer with size-based file rotation (`10 MB` default), JSON metadata sidecar, and strict path-traversal protection. |
| `sniff_sniff.runtime` | Coordinates sensors, DSP, KPI calculation, hardware stickers, experiment markers, network inventory, CSV logging, and non-blocking per-subscriber SSE queues. |
| `sniff_sniff.web.server` | `ThreadingHTTPServer` serving vendored Bootstrap 5.3.3 + Bootstrap Icons 1.11.3, single-page dashboard assets, JSON REST API, and SSE stream. |

## Web API Endpoints

| Method & Path | Purpose |
| :--- | :--- |
| `GET /` | Single-page Bootstrap 5 dashboard (`index.html`, cache-busted assets + live Git footer). |
| `GET /docs?page=<slug>` | Full offline documentation hub rendered from `README.md`, `docs/*.md`, and `CHANGELOG.md`. |
| `GET /api/docs?page=<slug>` | JSON payload with rendered documentation HTML and navigation catalog. |
| `GET /vendor/...` | Offline-vendored Bootstrap CSS/JS (with Popper) and Bootstrap Icons font/CSS. |
| `GET /favicon.svg` / `GET /favicon.ico` | Custom Sniff Sniff Wi-Fi radar-lens SVG app/tab icon. |
| `GET /qr.js` | Offline pure-JS ISO 18004 SVG QR code encoder for Phone Access modal. |
| `GET /api/status` | Full bootstrap payload (`build` version/commit metadata, mode, KPIs, thresholds, stickers, NIC info, history, markers, events). |
| `GET /api/logs?level=ALL&limit=120` | Live bounded in-memory application log ring buffer powering the Web UI Live System Logs modal. |
| `GET /api/events` | Server-Sent Events stream emitting `init`, `tick`, and `marker` events plus `: keepalive` heartbeats. |
| `GET /api/network?sweep=0\|1` | Local NIC telemetry, connected ADB devices, and LAN neighbor table (`sweep=1` runs a polite `/24` ARP probe). |
| `GET /api/scan` | On-demand nearby Wi-Fi AP scan from laptop and connected ADB phone(s) with co-channel flags. |
| `POST /api/adb/discover` | Runs 3-stage LAN ADB discovery and hot-attaches newly found phone(s) live via SSE `topology`. |
| `GET /api/watchlist` | Returns watched unconnected neighboring APs and their live RSSI/baseline/state. |
| `POST /api/watchlist` | Adds, removes, or clears watched unconnected BSSIDs (`{"action": "add\|remove\|clear", ...}`). |
| `POST /api/recalibrate` | Resets all sensor rolling baselines to `CALIBRATING`. |
| `POST /api/config` | Live-updates `delta_enter` (`0.5–20.0`) and `std_enter` (`0.2–10.0`). |
| `POST /api/marker` | Drops a named experiment bookmark (`{"note": "..."}`) onto the live chart and event feed. |
| `GET /api/sessions` | Lists recorded CSV files in `logs/`. |
| `GET /api/sessions/<name>` | Returns JSON chart series for the Saved Session Replay modal. |
| `GET /api/sessions/<name>/download` | Streams the raw CSV file as a browser download. |

## UI Layout & Modal Strategy

The dashboard puts all primary monitoring and inventory panels on a **single responsive page** and uses **Bootstrap 5 Modals, Tooltips, and Popovers** to expose deeper information without cluttering phone screens:
* **Tooltips** on every hardware sticker (e.g., `Intel Wireless 8265`, `iwlwifi`, `Monitor OK`, `TECNO CM6`, `Android 16`, `mt6789`) and every KPI tile.
* **Popovers** for contextual explanations (how RSSI/Fresnel sensing works, how `Δ` and `σ` thresholds interact).
* **6 Modals** for additional deep-dive data:
  1. **NIC & RF Hardware Details** (full PCI/driver/modes table + copyable UFW rule).
  2. **Phone Access & ADB Status** (LAN URL copy box + offline SVG QR + live USB/TCP ADB discovery).
  3. **Sensor Deep Telemetry** (expanded stickers, BSSID, TX/RX bitrates, avg signal floor, peak Δ, auto-settle count).
  4. **Drop Experiment Marker** (custom chart bookmark input).
  5. **Saved Session Replay** (dedicated `<canvas>` modal so inspecting old CSVs never interrupts the live stream).
  6. **Live System Logs** (real-time `/api/logs` viewer with level filters and 2.5s auto-refresh).

## Security & Privacy Model
* **Loopback-first:** Standalone `--mode laptop` binds `127.0.0.1` by default; LAN binding (`0.0.0.0`) is explicit via `--lan`, `--mode hybrid`, or `--mode phone`.
* **No shell injection:** All subprocesses use argument lists (`shell=False`) with strict regex validation on interface names and ADB targets.
* **Path safety:** Static `/vendor/` serving and CSV download/replay endpoints enforce strict root containment (`Path.relative_to` + `^[A-Za-z0-9_.-]+\.csv$`).
* **Git privacy:** `.gitignore` blocks `logs/`, `*.csv` (except `tests/fixtures/*.csv`), `*.meta.json`, `*.pcap*`, and `.env*`.
