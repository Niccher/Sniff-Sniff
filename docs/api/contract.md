# REST API & SSE Event Contract Reference

Base URL: `http://127.0.0.1:8765` (loopback default in `laptop` mode) or `http://<LAPTOP_LAN_IP>:8765` (`--lan` / `auto` / `hybrid` / `phone`).  
Machine-readable OpenAPI 3.0.3 spec: [openapi.yaml](openapi.yaml) · live at `GET /api/openapi.yaml`.

---

## 1. Status Code & Error Conventions

| Situation | HTTP Status | Body |
|---|---|---|
| Successful read / mutation | `200 OK` | Endpoint-specific JSON object (`{"ok": true, ...}` on mutations) |
| Invalid parameter, out-of-range threshold, or invalid BSSID/filename | `400 Bad Request` | `{"error": "<reason>"}` |
| Static path traversal blocked | `403 Forbidden` | `{"error": "Forbidden"}` |
| Unknown route or missing CSV session | `404 Not Found` | `{"error": "Not found"}` |

All JSON POST bodies are capped at `8192` bytes.

---

## 2. Core Pages & Assets

| Method | Path | Content-Type | Purpose |
|---|---|---|---|
| `GET` | `/` | `text/html; charset=utf-8` | Single-page Bootstrap 5 dashboard (cache-busted `?v=<asset_version>`). |
| `GET` | `/docs?page=<slug>` | `text/html; charset=utf-8` | Offline Markdown Documentation Hub (`quickstart`, `hub`, `setup`, `sensitivity`, `architecture`, `communication`, `api`, `threat-model`, `esp32`, `making-changes`, `troubleshooting`, `changelog`). |
| `GET` | `/favicon.svg` · `/favicon.ico` | `image/svg+xml` | Custom Sniff Sniff Wi-Fi radar-lens icon. |
| `GET` | `/api/openapi.yaml` | `application/yaml; charset=utf-8` | Full OpenAPI 3.0.3 contract specification. |
| `GET` | `/vendor/...`, `/qr.js`, `/app.js`, `/styles.css` | Asset MIME | Locally vendored Bootstrap 5.3.3, Bootstrap Icons, offline QR generator, and dashboard assets. |

---

## 3. Live Telemetry & Control Endpoints

| Method | Path | Request / Query | Response Summary |
|---|---|---|---|
| `GET` | `/api/status` | — | `build`, `mode`, `lan_ip`, `port`, `thresholds` (`delta_enter`, `std_enter`, `occupancy_hold_s`), `kpis`, `sensor_stickers`, `network_card` (with `verdict`), `phones`, `latest`, `history`, `markers`, `events`, `lan_devices`, `nearby_aps`, `watchlist`. |
| `GET` | `/api/events` | — | Live Server-Sent Events stream (`init`, `tick`, `marker`, `topology`, `watchlist`, plus `: keepalive` heartbeats). |
| `POST` | `/api/config` | `{"delta_enter": 3.0, "std_enter": 1.4, "occupancy_hold_s": 120}` | Live-updates thresholds (`delta_enter`: `0.5–20.0`, `std_enter`: `0.2–10.0`, `occupancy_hold_s`: `15–3600`). Returns `{"ok": true, "thresholds": {...}, "occupancy_hold_s": 120.0}`. |
| `POST` | `/api/recalibrate` | `{}` | Resets all sensor rolling baselines to `CALIBRATING`. |
| `POST` | `/api/marker` | `{"note": "Walked past desk"}` | Drops a named bookmark (max 120 chars) on the live chart and broadcasts SSE `marker`. |

---

## 4. Network Inventory, ADB Hot-Attach & Unconnected AP Watchlist

| Method | Path | Request / Query | Response Summary |
|---|---|---|---|
| `GET` | `/api/network?sweep=0\|1` | `sweep=1` runs polite `/24` ARP sweep | `network_card` (with `verdict` and `stickers`), `phones`, `adb_devices`, `lan_devices`. |
| `POST` | `/api/adb/discover` | `{}` | Runs 3-stage LAN ADB discovery and hot-attaches newly found phone(s) live, rolling CSV part-files and broadcasting SSE `topology`. |
| `GET` | `/api/scan` | — | On-demand nearby 2.4/5 GHz Wi-Fi AP scan from laptop + connected phone(s) with `co_channel` overlap flags. |
| `GET` | `/api/watchlist` | — | Returns `{"watchlist": [...]}` of up to 8 watched unconnected BSSIDs with live RSSI, baseline, delta, and state. |
| `POST` | `/api/watchlist` | `{"action": "add\|remove\|clear", "bssid": "aa:bb:cc:dd:ee:ff", "ssid": "..."}` | Adds, removes, or clears watched neighboring APs and broadcasts SSE `watchlist`. |

---

## 5. Logs, Sessions & Docs API

| Method | Path | Query | Response Summary |
|---|---|---|---|
| `GET` | `/api/logs` | `level=ALL\|DEBUG\|INFO\|MOTION\|WARNING\|ERROR`, `limit=1..250` | Returns `{"logs": [{"ts", "iso", "level", "component", "message"}]}` from the in-memory ring buffer. |
| `GET` | `/api/sessions` | — | Lists recorded CSV traces in `logs/` (`filename`, `size_bytes`, `modified_iso`, `sensor_ids`). |
| `GET` | `/api/sessions/<filename>` | — | Returns parsed JSON time-series for the Saved Session Replay modal. |
| `GET` | `/api/sessions/<filename>/download` | — | Streams raw `text/csv` attachment. |
| `GET` | `/api/docs?page=<slug>` | `page=<slug>` | Returns `{"slug", "title", "html", "catalog"}` for the in-app Quick Docs drawer. |
