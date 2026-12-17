# Automated Testing Guide

Sniff Sniff's test suite runs with **zero external test dependencies** via Python's built-in `unittest` discovery—and is equally compatible with `pytest`.

---

## 1. Running the Test Suite

```bash
# Built-in zero-dependency runner (recommended)
./sniff test

# Direct unittest invocation for a single module
python3 -m unittest tests/test_fusion.py -v

# Optional pytest + linters (in .venv)
.venv/bin/pytest -q
.venv/bin/ruff check src tests
.venv/bin/mypy src
```

---

## 2. Test Module Map

| Test File | Coverage |
|---|---|
| `tests/test_detector.py` | Calibration, still/motion hysteresis, BSSID roam reset, auto-settle plateau re-locking, stale/offline health. |
| `tests/test_fusion.py` | Standalone & hybrid multi-path fusion, threshold updates, recalibration, and `Occupied / Quiet` → `Clear / Likely Empty` hold timer. |
| `tests/test_parsers.py` | Linux `iw`/`/proc/net/wireless`, Windows `netsh`, macOS `wdutil`, Android ADB, scan parsers, injection blocking, and Wi-Fi auto-failover. |
| `tests/test_network_info.py` | `lspci`, `iw`, `ip neigh`, `arp -a`, chipset `SensingVerdict` tiers, and hardware stickers. |
| `tests/test_adb_discover.py` | `adb mdns services` parsing, port lists, and live localhost TCP socket probe. |
| `tests/test_ap_watcher.py` | BSSID validation, unconnected watchlist motion tracking, and dynamic CSV part-file rolling on hot-attach. |
| `tests/test_monitor_beacon.py` | Binary Radiotap + 802.11 Beacon/Probe Response packet parsing and malformed-frame safety. |
| `tests/test_esp32_csi.py` | I/Q amplitude math, Espressif `CSI_DATA` CSV & JSON parsers, and live localhost UDP packet delivery. |
| `tests/test_logging_utils.py` | `NO_COLOR`, ANSI/JSONL formatters, `MOTION` level, ring-buffer capping/filtering, and rotating log file output. |
| `tests/test_alerts.py` | Webhook URL validation and notification cooldown debounce. |
| `tests/test_storage.py` | Rotating CSV logging, path-traversal guards, and replay series loading. |
| `tests/test_installer.py` | `.desktop` & `systemd` unit generation, temp-home install/uninstall, and `.pyz` archive verification. |
| `tests/test_cli.py` | Argument parsing for all subcommands/flags, root `./sniff` shortcut expansion, and replay exit codes. |
| `tests/test_versioning_and_docs.py` | Git build info, GFM escaped-pipe tables, XSS sanitization, `DOC_CATALOG` rendering, `mkdocs.yml` nav verification, and Markdown link integrity. |
| `tests/test_web_api.py` | Live `ThreadingHTTPServer` integration tests: `/`, `/docs`, `/api/openapi.yaml`, `/favicon.svg`, `/api/status`, live SSE `/api/events`, `/api/config`, `/api/logs`, `/api/watchlist`, `/api/sessions`, and auto-port fallback. |

---

## 3. Testing Conventions

- **Always use `http.client.HTTPConnection("127.0.0.1", port)`** in live HTTP/SSE tests instead of `urllib.request.urlopen`, so local proxy environment variables (`http_proxy`) never intercept loopback requests.
- **Deterministic replay fixtures:** Keep synthetic traces in `tests/fixtures/sample_session.csv`; never commit real home Wi-Fi captures.
