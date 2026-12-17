# Architecture Overview

Sniff Sniff is a **self-contained, single-repository, zero-dependency** Python 3.12 Wi-Fi RF motion and presence vision system. Every receiver implements a uniform `BaseSensor` interface so the DSP core, room fusion engine, CSV persistence, terminal dashboard, and single-page web UI remain completely decoupled from OS-specific wireless tooling.

---

## 1. Component & Data-Flow Diagram

```mermaid
flowchart TB
    subgraph Clients ["Client Layer (100% Offline LAN)"]
        Browser["Desktop & Phone Browsers\nVendored Bootstrap 5.3.3 + HTML5 Canvas\n2D Room Grid · Waveforms · 6 Modals"]
        Term["Terminal CLI\nANSI Sparklines + Event Ticker"]
    end

    subgraph Runtime ["Sniff Sniff Runtime Process (Python 3.12 Stdlib)"]
        Server["SniffHttpServer (:8765)\nREST · SSE /api/events · /docs · /api/openapi.yaml"]
        Orch["MonitoringRuntime\nTick Loop (~3.3 Hz) · Live Hot-Attach · SSE Fan-out"]
        Fusion["RoomFusionEngine\nSTILL / MOTION / MULTI_PATH\nOccupied -> Likely Empty Hold Timer"]
        DSP["AdaptiveMotionDetector (1..N)\nMedian Baseline · Jitter σ · Hysteresis · Auto-Settle"]
        Watcher["MultiApWatcher\nUnconnected Neighbor APs (4s sweeps)"]
        Inv["Network Inventory & Verdict\nNIC Specs · Chipset Verdict · LAN ARP · Stickers"]
        Logs["Logging & Persistence\nSessionLogger (10 MB CSV) · RingBuffer (/api/logs)"]
        Alerts["MotionNotifier\nnotify-send + Validated Webhook"]
    end

    subgraph Hardware ["RF Sensors (BaseSensor Implementations)"]
        Laptop["LaptopWifiSensor\nLinux iw/procfs (Auto-Failover)\nWindows netsh · macOS wdutil"]
        Phone["AndroidAdbSensor\nPersistent adb shell\n+ 3-Stage /24 Discovery"]
        ESP["Esp32CsiSensor\nUDP / Linux termios Serial\n52-Subcarrier I/Q Amplitudes"]
        Replay["CsvReplaySensor\nDeterministic Offline Playback"]
    end

    Browser -->|"HTTP REST + Live SSE"| Server
    Server --> Orch
    Orch --> DSP
    DSP --> Fusion
    Fusion --> Logs
    Fusion --> Alerts
    Fusion --> Term
    Orch --> Watcher
    Orch --> Inv
    Laptop --> Orch
    Phone --> Orch
    ESP --> Orch
    Replay --> Orch
```

---

## 2. Component Directory Map

| Component | Path | Runtime / Tech | Responsibility |
|---|---|---|---|
| **Root Launcher** | `sniff` | Python 3.12 | Zero-config CLI wrapper (`./sniff`, `laptop`, `phone`, `hybrid`, `test`, `build-pyz`). |
| **Configuration & Versioning** | `src/sniff_sniff/config.py`, `versioning.py` | Dataclasses, Git CLI | Typed `AppConfig`, `DetectorProfile` presets, input validators, build/commit metadata. |
| **Logging Subsystem** | `src/sniff_sniff/logging_utils.py` | `logging`, `RotatingFileHandler` | Wall-clock ANSI/JSONL formatters, `NO_COLOR`, custom `MOTION` level (`25`), `/api/logs` ring buffer. |
| **RF Sensors** | `src/sniff_sniff/sensors/` | Subprocess / Socket / `termios` | `BaseSensor` implementations (`laptop`, `android_adb`, `adb_discover`, `ap_watcher`, `scanner`, `monitor_beacon`, `esp32_csi`, `replay`). |
| **DSP & Room Fusion** | `src/sniff_sniff/dsp/` | Pure Python `statistics` | `AdaptiveMotionDetector` and `RoomFusionEngine` (occupancy hold timer, KPIs, event/marker history). |
| **Hardware Inventory** | `src/sniff_sniff/network_info.py`, `doctor.py` | `iw`, `lspci`, `ip`, `arp` | NIC telemetry, `SensingVerdict` tiers, hardware stickers, LAN neighbor hosts, and `doctor` diagnostics. |
| **Persistence** | `src/sniff_sniff/storage/logger.py` | `csv`, `json`, `pathlib` | Rotating CSV writer (10 MB), hot-attach schema part-files, JSON metadata sidecar, path-safe session loader. |
| **Web Server & Docs Hub** | `src/sniff_sniff/web/` | `ThreadingHTTPServer`, `importlib.resources` | Single-page UI, vendored Bootstrap 5/Icons, offline SVG QR, `docs_renderer.py`, `/api/openapi.yaml`, SSE broker. |
| **Packaging & Installer** | `src/sniff_sniff/installer.py` | `zipapp`, `pathlib` | Rootless Linux `.desktop` + user `systemd` installer and standalone `dist/sniff-sniff.pyz` builder. |

---

## 3. Trust Boundaries & Design Principles

1. **Loopback by default, explicit LAN opt-in:** `./sniff laptop` binds `127.0.0.1:8765`. LAN exposure (`0.0.0.0:8765`) requires `--lan`, `./sniff`, `hybrid`, or `phone`.
2. **Zero external runtime egress:** No telemetry, no analytics, no CDNs—all Bootstrap CSS/JS/fonts, QR generation, and Markdown rendering execute 100% locally.
3. **Subprocess & path containment:** Every OS tool invocation uses argument lists (`shell=False`) with regex-validated inputs; static assets and CSV endpoints enforce `Path.relative_to()` containment.
4. **In-place live UI rendering:** Frontend state updates patch sensor cards and 2D `<canvas>` frames in place without `innerHTML`, avoiding XSS vectors and Bootstrap tooltip leaks.
