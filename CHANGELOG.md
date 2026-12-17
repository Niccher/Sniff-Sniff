# Changelog

All notable changes to **Sniff Sniff** are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and [Semantic Versioning](https://semver.org/).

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
