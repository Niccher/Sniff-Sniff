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
| `sniff_sniff.config` | Typed `AppConfig`, `RunMode` (`auto`, `laptop`, `phone`, `hybrid`), `DetectorProfile` presets, and input validators. |
| `sniff_sniff.doctor` | Inspects Linux wireless hardware (`lspci`, `iw`, `/proc/net/wireless`), ADB devices, LAN IP, and UFW rules. |
| `sniff_sniff.network_info` | Inspects full local NIC specs (PCI ID, driver, channel/width, TX power, bitrates, retries, monitor/CSI flags), Android device properties (`brand`, `model`, Android version, SoC), hardware sticker generation, and LAN device discovery (`ip neigh` + optional `/24` UDP ARP probe). |
| `sniff_sniff.sensors.base` | Thread-safe `BaseSensor` ABC and immutable `Sample` dataclass (RSSI, BSSID, SSID, frequency, TX/RX bitrates). |
| `sniff_sniff.sensors.laptop` | Auto-discovers Linux wireless interface, polls `iw dev <iface> link` (falling back to `/proc/net/wireless`), and runs an optional lightweight gateway ping. |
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
| `GET /` | Single-page Bootstrap 5 dashboard (`index.html`). |
| `GET /vendor/...` | Offline-vendored Bootstrap CSS/JS (with Popper) and Bootstrap Icons font/CSS. |
| `GET /api/status` | Full bootstrap payload (mode, KPIs, thresholds, stickers, NIC info, history, markers, events). |
| `GET /api/events` | Server-Sent Events stream emitting `init`, `tick`, and `marker` events plus `: keepalive` heartbeats. |
| `GET /api/network?sweep=0\|1` | Local NIC telemetry, connected ADB devices, and LAN neighbor table (`sweep=1` runs a polite `/24` ARP probe). |
| `GET /api/scan` | On-demand nearby Wi-Fi AP scan from laptop and connected ADB phone(s) with co-channel flags. |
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
* **5 Modals** for additional deep-dive data:
  1. **NIC & RF Hardware Details** (full PCI/driver/modes table + copyable UFW rule).
  2. **Phone Access & ADB Status** (LAN URL copy box + live USB/TCP ADB devices).
  3. **Sensor Deep Telemetry** (expanded stickers, BSSID, TX/RX bitrates, avg signal floor, peak Δ, auto-settle count).
  4. **Drop Experiment Marker** (custom chart bookmark input).
  5. **Saved Session Replay** (dedicated `<canvas>` modal so inspecting old CSVs never interrupts the live stream).

## Security & Privacy Model
* **Loopback-first:** Standalone `--mode laptop` binds `127.0.0.1` by default; LAN binding (`0.0.0.0`) is explicit via `--lan`, `--mode hybrid`, or `--mode phone`.
* **No shell injection:** All subprocesses use argument lists (`shell=False`) with strict regex validation on interface names and ADB targets.
* **Path safety:** Static `/vendor/` serving and CSV download/replay endpoints enforce strict root containment (`Path.relative_to` + `^[A-Za-z0-9_.-]+\.csv$`).
* **Git privacy:** `.gitignore` blocks `logs/`, `*.csv` (except `tests/fixtures/*.csv`), `*.meta.json`, `*.pcap*`, and `.env*`.
