# Sniff Sniff — Engineering Documentation

This directory documents the architecture, sensor protocols, DSP math, REST/SSE contracts, and operations of **Sniff Sniff**, a zero-dependency local-first Wi-Fi RF motion and presence vision system. Operators who only want to run the app should start at the root [README.md](../README.md).

---

## Current Product Decisions

| Area | Implementation |
|---|---|
| **Runtime** | Personal, single-user, local-only service (zero third-party Python dependencies). Standalone laptop mode binds `127.0.0.1:8765`; LAN exposure (`0.0.0.0:8765`) is explicit via `--lan`, `./sniff`, `hybrid`, or `phone` (with automatic port fallback `8765–8780`). |
| **Sensors** | Polymorphic `BaseSensor` hierarchy: `LaptopWifiSensor` (Linux `iw`/procfs with NIC auto-failover, Windows `netsh`, macOS `wdutil`), `AndroidAdbSensor` (persistent `adb shell` + 3-stage `/24` discovery & live hot-attach), `Esp32CsiSensor` (UDP/serial 52-subcarrier CSI), `MultiApWatcher`, `MonitorBeaconSniffer` (raw `AF_PACKET` 802.11 Radiotap), and `CsvReplaySensor`. |
| **DSP & Presence** | `AdaptiveMotionDetector` (rolling median baseline, `pstdev` jitter, hysteresis exit hold, BSSID roam reset, flat-plateau auto-settle) fed into `RoomFusionEngine` with a configurable `occupancy_hold_s` (`120s` default) translating `STILL` into honest **Occupied / Quiet** → **Clear / Likely Empty** states. |
| **Web UI** | Single-page vendored Bootstrap 5.3.3 + Bootstrap Icons 1.11.3 + HTML5 `<canvas>` (100% offline, zero `innerHTML`, hover-only tooltip hygiene, Dark/Light themes, 2D Room Activity Grid with double-click zone renaming, Live Sensitivity Margin Gauge, offline SVG QR code, and 6 Bootstrap modals). |
| **API & Streaming** | JSON REST + Server-Sent Events (`/api/events` emitting `init`, `tick`, `marker`, `topology`, `watchlist`), live OpenAPI 3.0.3 spec (`/api/openapi.yaml`), and bounded in-memory log ring buffer (`/api/logs`). |
| **Packaging & Ops** | Self-sustaining `./sniff` launcher, single-file portable `dist/sniff-sniff.pyz` zipapp (`importlib.resources` asset & doc loading), and rootless Linux `.desktop` + user `systemd` installer. |

---

## Documentation Index

| Topic | Description | Link |
|---|---|---|
| **User & Operator Guides** | Setup, CLI/UI config, 3-minute sensitivity calibration, and troubleshooting. | [Setup & Run](user/setup-and-run.md) · [Configuration](user/configuration.md) · [Sensitivity & Room Setup](user/sensitivity-and-room-setup.md) · [Troubleshooting](user/troubleshooting.md) |
| **Architecture Overview** | Component boundaries, Mermaid topology, directory map, and trust boundaries. | [Architecture Overview](architecture/overview.md) |
| **Communication & Streaming** | REST, SSE, ADB persistent shell, UDP CSI protocols, and sequence diagrams. | [Communication](architecture/communication.md) |
| **Data & Storage** | Rotating CSV schema, dynamic hot-attach part-files, JSON sidecars, and `localStorage`. | [Data & Storage](architecture/data-and-storage.md) |
| **Deployment & Packaging** | `./sniff`, single-file `.pyz` zipapp, `.desktop` / `systemd --user`, and LAN UFW. | [Deployment](architecture/deployment.md) |
| **Threat Model (STRIDE)** | LAN exposure, Wireless ADB, monitor mode privileges, and injection/traversal defenses. | [Threat Model](architecture/threat-model.md) |
| **API Contract & OpenAPI** | Canonical REST endpoints, status codes, SSE payloads, and OpenAPI 3.0.3 YAML. | [API Contract](api/contract.md) · [OpenAPI 3.0 Spec](api/openapi.yaml) |
| **Sensor Handbooks** | Deep dives into Laptop Wi-Fi, Android ADB, ESP32-S3 CSI, and Passive 10 Hz Monitor. | [Laptop Wi-Fi](sensors/laptop-wifi.md) · [Android ADB](sensors/android-adb.md) · [ESP32-S3 CSI](sensors/esp32-csi.md) · [Passive Monitor](sensors/passive-monitor.md) |
| **Engineering & Quality** | Local dev, Change Matrix + new sensor recipe, DSP math, testing, and releases. | [Local Dev](engineering/local-development.md) · [Making Changes](engineering/making-changes.md) · [DSP & Presence](engineering/dsp-and-presence.md) · [Testing](engineering/testing.md) · [Release](engineering/release.md) |
| **Operational Runbooks** | `systemd --user` restarts, monitor-mode Wi-Fi recovery, and CSV trace archiving. | [Service & Wi-Fi Recovery](runbooks/service-operations.md) · [Data Backup & Export](runbooks/data-backup-and-export.md) |
| **Architecture Decisions (ADRs)** | Recorded rationale behind core engineering trade-offs. | [ADR 0001](adr/0001-zero-dependency-stdlib-and-vendored-ui.md) · [ADR 0002](adr/0002-adaptive-median-dsp-and-occupancy-hold.md) · [ADR 0003](adr/0003-persistent-adb-shell-and-lan-auto-discovery.md) · [ADR 0004](adr/0004-offline-markdown-docs-hub-and-zipapp-packaging.md) |

---

## Quick Technology Reference

- **Runtime:** Python 3.12+ Standard Library (zero `pip` runtime dependencies)
- **Web Server:** `http.server.ThreadingHTTPServer` + Server-Sent Events (`/api/events`)
- **Frontend:** Vendored Bootstrap 5.3.3 + Bootstrap Icons 1.11.3 + Vanilla ES6 + HTML5 `<canvas>`
- **Logging:** Millisecond wall-clock ANSI/JSONL + 5 MB rotating files + 250-entry `/api/logs` buffer
- **Packaging:** `./sniff` root launcher + `./sniff build-pyz` (`dist/sniff-sniff.pyz`) + `./sniff install-service`

Run `./sniff doctor` for a hardware preflight and `./sniff test` for the automated test suite.
