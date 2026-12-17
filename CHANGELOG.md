# Changelog

All notable changes to **Sniff Sniff** are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and [Semantic Versioning](https://semver.org/).

## [0.5.0] - 2026-12-17

### Added
- **Honest Smart-Home Presence Labels & Occupancy Hold Timer:** Added stateful `presence_state` / `presence_label` tracking (`Occupied / Quiet` → `Clear / Likely Empty`) in `RoomFusionEngine` with configurable `--occupancy-hold` (default `120s`), live UI selector (`1m / 2m / 5m / 10m` via `POST /api/config`), and a **Plain / RF Tech** label toggle persisted in `localStorage`.
- **Live Noise vs. Trigger Margin Gauge:** Added a live sensitivity margin meter comparing current `Max Δ` against `delta_enter` (`Quiet Margin` / `Near Trigger` / `Triggered`) so room thresholds can be tuned visually in seconds.
- **Double-Click 2D Canvas Zone Renaming:** Double-click any node (Router, Laptop, Phone, ESP32-S3, Watched AP) on the 2D Room Grid to assign custom room zone names persisted in `localStorage` and shown in motion banners.
- **Dual-Audience Engineering Documentation Portal, OpenAPI 3.0.3 & Material for MkDocs:** Reorganized `docs/` into `user/`, `architecture/`, `api/` (including `openapi.yaml` also served live at `GET /api/openapi.yaml`), `sensors/`, `engineering/`, `runbooks/`, and `adr/` (ADRs `0001–0004`), paired with `mkdocs.yml`, `.github/workflows/docs-verify.yml`, `CONTRIBUTING.md`, `SECURITY.md`, and a `Chege-Agent`-aligned `README.md` (250 lines).
- **Automated Documentation Link & Nav Integrity Tests:** Added tests verifying zero broken relative Markdown links across `README.md` and `docs/**/*.md`, every `mkdocs.yml` nav entry, and every `DOC_CATALOG` page (including inside `dist/sniff-sniff.pyz`).

### Fixed
- **Watched Neighbor AP Corridor Anchor on 2D Room Grid:** Dashed Watched AP Fresnel ellipses now anchor to the **Laptop** receiver node (matching real RF physics) instead of the home Router.

## [0.4.0] - 2026-12-17

### Added
- **2D Room Activity Grid ("Wi-Fi Camera" View):** Interactive draggable floorplan canvas showing Router, Laptop, Phone, ESP32-S3, and Watched AP nodes with real-time glowing Fresnel-zone ellipses, persisted in `localStorage` with a 2D Grid / Link List toggle and layout reset.
- **Rich Structured Logging & Live System Logs Modal:** Wall-clock millisecond timestamps, `NO_COLOR`-compliant ANSI terminal badges (`DEBUG`, `INFO`, `MOTION!`, `WARN`, `ERROR`), `--log-level` / `-v` / `-q` / `--log-json` / `--log-http` / `--no-color` / `--force-color` flags, 5 MB rotating log files, in-memory ring buffer (`GET /api/logs`), and a live-filtering **Logs** modal in the Web UI.
- **Custom SVG Browser Tab & App Icon:** Crisp Wi-Fi radar-lens `favicon.svg` served at `/favicon.svg` and `/favicon.ico`, linked in `/` and `/docs`, and embedded in the Linux `.desktop` launcher.
- **ESP32-S3 CSI Sensor Plugin (`esp32_csi.py` & `docs/esp32_csi.md`):** Zero-dependency UDP (`--esp32-udp 5566`) and Linux `termios` serial (`--esp32-serial /dev/ttyUSB0`) reader supporting Espressif `CSI_DATA` CSV and compact JSON frames, elevating the Chipset Verdict banner to `CSI & RSSI Ready (ESP32-S3)` when attached.
- **Wi-Fi Interface Auto-Failover:** `LaptopWifiSensor` automatically discovers and fails over to an active secondary wireless adapter (e.g., USB dongle `wlan1`) if the active NIC drops mid-session.
- **Linux Service Installer & Single-File Portable `.pyz` Builder (`installer.py`):** `./sniff install-service` / `uninstall-service` for rootless `.desktop` and user `systemd` setup, plus `./sniff build-pyz` to bundle the entire app, vendored Bootstrap 5 assets, and docs into one standalone `dist/sniff-sniff.pyz` zipapp.
- **Enriched Terminal CLI (`./sniff cli`):** Wall-clock timestamps, visual RF disturbance intensity meter, and a live 4-line scrolling event ticker.

### Fixed
- **Markdown Table Escaped-Pipe Rendering Glitch (`/docs?page=quickstart`):** Fixed `_split_table_row()` in `docs_renderer.py` to split only on unescaped `|` characters (`(?<!\\)\|`), unescape `\|` → `|`, and pad short rows so endpoints like `/api/network?sweep=0|1` render cleanly without spilling into extra columns.

## [0.3.1] - 2026-12-17

### Added
- **Wi-Fi Sensing Chipset Compatibility Verdict (`SensingVerdict`):** Evaluates whether the local Wi-Fi adapter is `CSI & RSSI Ready`, `RSSI Ready · No Raw CSI`, or `No Wi-Fi Sensing Card`, showing an informative banner in the Web UI and a clear verdict in `./sniff doctor` and startup logs.
- **Dark & Light Theme Switcher:** Native Bootstrap 5 `data-bs-theme` toggle persisted in `localStorage` across both `/` and `/docs`, including theme-aware `<canvas>` waveforms and PNG exports.
- **Out-of-the-Box Fallbacks:** Automatic next-free-port binding (`8765–8780`) when default port is occupied, graceful `standby` mode if no Wi-Fi card or phone is attached yet, and optional `--open` browser auto-launch.
- **Expanded Wi-Fi-as-a-Camera README (~245 lines):** Full Fresnel-zone room setup diagram, layered architectural plan, DSP profile reference, complete tech stack, REST/SSE API table, and CSI upgrade roadmap.

## [0.3.0] - 2026-12-17

### Added
- **Fast LAN ADB Auto-Discovery (`adb_discover.py` & `./sniff find-phone`):** 3-stage pipeline checking online USB/TCP ADB devices, `adb mdns services`, and a 64-worker parallel `/24` TCP:5555 probe with automatic `adb connect` (opt-out via `--no-adb-discover`).
- **Live Zero-Restart Phone Hot-Attach:** Click **Scan LAN & Attach Phone** inside the Phone Access modal (`POST /api/adb/discover`) to discover, connect, and attach a phone directly into the running dashboard and RF Link Map (with clean CSV schema part-file rolling and SSE `topology` events).
- **Unconnected Multi-AP Signal Watcher (`ap_watcher.py`):** Toggle **Watch** on up to 8 neighboring Wi-Fi routers in the Nearby APs table (`GET/POST /api/watchlist`, SSE `watchlist` events) to track multi-directional RF shifts without root or disconnecting your internet.
- **Passive 802.11 Radiotap Beacon Sniffer (`sudo ./sniff monitor --channel <N>`):** Pure-Python raw `AF_PACKET` Radiotap + 802.11 Beacon/Probe Response parser capturing ~10 Hz passive RSSI per router on any channel with guaranteed managed-mode restoration via `MonitorInterfaceGuard`.

## [0.2.0] - 2026-12-17

### Added
- **Self-sustaining launcher (`./sniff` & `python3 sniff.py`):** Single-command startup without `PYTHONPATH` or virtual environments (`./sniff`, `./sniff laptop`, `./sniff phone`, `./sniff hybrid`, `./sniff doctor`, `./sniff scan`, `./sniff test`).
- **In-app Documentation Hub:** Dedicated offline `/docs` page rendered directly from `README.md`, `docs/*.md`, and `CHANGELOG.md` plus a Quick Docs Bootstrap Offcanvas drawer on the live dashboard.
- **Versioning & Build Footer:** Live `versioning.py` metadata (`v0.2.0`, `API v1`, Git commit hash and commit date) in `/api/status`, cache-busted static asset query strings (`?v=...`), and page footer on both `/` and `/docs`.
- **Visual RF Link Diagram (Mini Room Map):** Live topology connecting Router → Laptop / Phone with pulsing status links and editable custom room names stored in `localStorage`.
- **Offline SVG QR Code:** Pure-JS QR code in the Phone Access modal for instant phone scanning without internet access.
- **One-Click PNG Chart Export:** Save live or replayed waveform snapshots directly from `<canvas>`.
- **Cross-Platform Wi-Fi & LAN Parsers:** Windows (`netsh wlan`, `arp -a`) and macOS (`system_profiler` / `wdutil`, `arp -a`) backends plus Linux default-route Ethernet fallback when running `--mode phone` on a wired host.
- **Optional Motion Alert Notifications:** Browser Notification toggle and CLI `--notify` / `--webhook` with cooldown debounce.

### Fixed
- **Stuck Bootstrap Tooltips:** Refactored sensor card updates to patch DOM metrics in place, dispose child tooltips before dynamic table refreshes, and switched button/sticker tooltips to `trigger: "hover"`.
- **DOM Hygiene & Dynamic Placeholders:** Replaced remaining `innerHTML` icon inserts in `app.js` with `createElement` and removed the static subnet placeholder in `index.html`.

## [0.1.0] - 2026-12-17

### Added
- Initial zero-dependency Python 3.12 package (`sniff-sniff`) with standalone Linux laptop mode, standalone Android ADB phone mode, hybrid multi-node mode, and offline CSV replay.
- Adaptive DSP motion detector (median baseline, hysteresis cooldown, AP BSSID roam reset, and auto-settle plateau recalibration) and `RoomFusionEngine`.
- Offline-vendored Bootstrap 5.3.3 + Bootstrap Icons 1.11.3 single-page web dashboard with hardware stickers, live `<canvas>` waveforms, activity heatmap strip, KPI tiles, experiment markers, LAN device discovery, nearby AP scanner, and 5 detail modals.
- Rotating CSV session logger with path-safe session loading, hardware `doctor`, 23 unit/API tests, documentation, and GitHub Actions CI.
