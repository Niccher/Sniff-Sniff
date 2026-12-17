# Data & Storage Design

Sniff Sniff uses **zero external databases**—all persisted artifacts are plain, human-inspectable CSV files, JSON sidecars, rotating text/JSONL logs, and browser-local `localStorage` keys.

---

## 1. On-Disk Artifacts (`logs/`, Gitignored)

| File Pattern | Writer | Rotation / Bounds | Purpose |
|---|---|---|---|
| `logs/rssi_YYYYMMDD_HHMMSS.csv` | `SessionLogger` | Rotates at `10 MB` (`max_log_bytes`) into `..._part2.csv`, or immediately when a new sensor is hot-attached | Raw timestamped RSSI & state telemetry for offline replay (`./sniff replay`) and Saved Sessions modal. |
| `logs/rssi_YYYYMMDD_HHMMSS.meta.json` | `SessionLogger` | 1 sidecar per session | Session metadata (`mode`, `sensor_ids`, start timestamp, part files). |
| `logs/sniff_app.log` / `sniff_app.jsonl` | `logging_utils.py` (`RotatingFileHandler`) | `5 MB × 3 backups` | Persistent structured application & RF motion transition logs. |

---

## 2. CSV Session Schema

Columns are generated dynamically from the active `sensor_ids` list so 1-sensor (laptop-only) and N-sensor (hybrid + ESP32-S3) logs share the exact same loader:

```csv
timestamp_iso,elapsed_s,room_state,laptop_rssi,laptop_baseline,laptop_delta,laptop_std,laptop_state,phone_rssi,phone_baseline,phone_delta,phone_std,phone_state
2026-12-17T10:00:00.000,0.00,CALIBRATING,-43.0,-43.0,0.00,0.00,CALIBRATING,-49.0,-49.0,0.00,0.00,CALIBRATING
```

### Dynamic Schema Rolling on Live Hot-Attach
When you start in laptop-only mode and later click **Scan LAN & Attach Phone** live, `SessionLogger.update_sensors(new_ids)` cleanly closes the single-sensor CSV and opens a new `*_part2.csv` with the expanded header (`laptop_*` + `phone_*`). This guarantees every CSV file remains strictly rectangular and RFC-4180 valid.

---

## 3. In-Memory Bounded Buffers

To keep memory usage flat during 24/7 operation:
- **Waveform history (`MonitoringRuntime._history`):** `deque(maxlen=300)` (~90 seconds at 3.3 Hz).
- **Experiment markers (`MonitoringRuntime._markers`):** `deque(maxlen=100)`.
- **Motion event timeline (`RoomFusionEngine._events`):** `deque(maxlen=200)`.
- **In-app log ring buffer (`RingBufferLogHandler`):** `deque(maxlen=250)` feeding `GET /api/logs`.
- **Per-client SSE queues:** `queue.Queue(maxsize=40)` dropping stale frames on slow clients so one stalled mobile tab never blocks the runtime loop.

---

## 4. Browser `localStorage` Keys

All UI customizations stay strictly on the viewing browser (never uploaded):
- `sniff_theme_v1` — `"dark"` or `"light"`
- `sniff_label_mode_v1` — `"plain"` or `"tech"`
- `sniff_room_layout_v1` — Normalized `[0..1]` `(x, y)` coordinates for dragged 2D Room Grid nodes
- `sniff_custom_labels_v1` — Custom zone names (e.g., `{"router": "Hallway", "laptop": "Desk", "phone": "Door"}`)
