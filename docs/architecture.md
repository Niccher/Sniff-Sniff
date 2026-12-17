# Architecture Guide

## Pipeline Overview

```text
RF Receivers                 Processing                     Outputs
────────────                 ──────────                     ───────
LaptopWifiSensor    ──┐
AndroidAdbSensor(s) ──┼──► MonitoringRuntime ──► AdaptiveMotionDetector ──► RoomFusionEngine
CsvReplaySensor     ──┘                                                        │
                                                 ┌─────────────────────────────┼───────────────────────┐
                                                 ▼                             ▼                       ▼
                                           SessionLogger               SniffHttpServer (SSE)     Terminal CLI
                                           (rotating CSV)              (Desktop + Mobile UI)    (ANSI sparklines)
```

## Module Responsibilities

| Module | Purpose |
| :--- | :--- |
| `sniff_sniff.config` | Typed `AppConfig`, `DetectorProfile` presets (`LAPTOP_PROFILE`, `ANDROID_ADB_PROFILE`), and input validators. |
| `sniff_sniff.doctor` | Inspects Linux wireless hardware (`lspci`, `iw`, `/proc/net/wireless`), ADB devices, LAN IP, and UFW rules. |
| `sniff_sniff.sensors.base` | Thread-safe `BaseSensor` ABC and immutable `Sample` dataclass. |
| `sniff_sniff.sensors.laptop` | Auto-discovers Linux wireless interface, polls `iw dev <iface> link` (falling back to `/proc/net/wireless`), and runs an optional lightweight gateway ping to keep fresh frames flowing. |
| `sniff_sniff.sensors.android_adb` | Maintains a single persistent `adb -s <target> shell` loop (avoiding per-tick process spawn overhead), cleans up its remote keepalive ping via shell `trap`, and reconnects with exponential backoff (`2s → 15s`). |
| `sniff_sniff.sensors.scanner` | Non-root nearby AP scanner (`nmcli` on Linux + `cmd wifi list-scan-results` on Android). |
| `sniff_sniff.sensors.replay` | Deterministic CSV playback sensor supporting both 1-sensor and multi-sensor logs. |
| `sniff_sniff.dsp.detector` | `AdaptiveMotionDetector`: median baseline, rolling jitter (`pstdev`), hysteresis exit cooldown, BSSID roam reset, and auto-settle baseline re-locking. |
| `sniff_sniff.dsp.fusion` | `RoomFusionEngine`: aggregates 1..N detectors into `STILL`, `MOTION`, `MULTI_PATH_MOTION`, `CALIBRATING`, or `OFFLINE` plus a bounded `MotionEvent` feed. |
| `sniff_sniff.storage.logger` | Dynamic-column CSV writer with size-based file rotation (`10 MB` default), JSON metadata sidecar, and strict path-traversal protection (`resolve_safe_session_path`). |
| `sniff_sniff.runtime` | Coordinates sensors, DSP, logging, a 240-tick history ring buffer (for instant late-joining browsers), and non-blocking per-subscriber SSE queues. |
| `sniff_sniff.web.server` | `ThreadingHTTPServer` serving vanilla HTML/CSS/Canvas UI, JSON REST endpoints, and Server-Sent Events (`/api/events`). |

## DSP Motion Detection Model

1. **Warmup (`CALIBRATING`):** Collects `warmup_samples` readings to establish an initial median baseline.
2. **Motion Entry:** Enters `MOTION` when either:
   * `|RSSI - baseline| >= delta_enter` (body attenuation / Fresnel shadowing), **or**
   * `pstdev(jitter_window) >= std_enter` (multipath scattering / flutter).
3. **Hysteresis Exit:** Returns to `STILL` only after both `delta < delta_exit` and `std < std_exit` persist for `exit_cooldown_s`, preventing rapid state chatter.
4. **Auto-Settle Recalibration:** If a receiver shifts to a new resting RSSI plateau (e.g., a phone is moved or a door stays open) and remains flat (`std <= settle_std`) for `settle_seconds`, the baseline re-locks smoothly to the new median and emits a `RECALIBRATED` event instead of staying stuck in `MOTION`.
5. **BSSID Roam Reset:** Changing AP BSSID immediately resets the rolling buffers to `CALIBRATING`.

## Adding New Sensors (e.g., ESP32 CSI or PicoScenes)

Subclass `BaseSensor` in `src/sniff_sniff/sensors/`:
1. Implement `start()` and `stop()` managing your reader thread or socket/serial stream.
2. Call `self._publish_sample(Sample(rssi=..., timestamp=time.time()))` for each reading (or an aggregated CSI amplitude metric).
3. Register the sensor in `MonitoringRuntime` with a tuned `DetectorProfile`.

The DSP detector, room fusion, rotating CSV logger, CLI dashboard, and live web UI automatically adapt to any number of registered sensors.

## Security & Privacy Model
* **Loopback-first:** Standalone laptop mode binds `127.0.0.1` by default; LAN exposure (`0.0.0.0`) is explicit via `--lan` or `--mode hybrid`.
* **No shell injection:** All local commands use argument lists (`subprocess` without `shell=True`), and interface names / ADB targets are strictly regex-validated.
* **Path safety:** Session download/replay APIs enforce `^[A-Za-z0-9_.-]+\.csv$` and verify resolved paths stay strictly inside `log_dir`.
* **Git privacy:** `.gitignore` excludes `logs/` so private home SSIDs, BSSIDs, and MAC addresses are never committed.
