# Runbook: Data Backup, Export & Cleanup

All recorded RSSI telemetry and rotating logs stay locally inside `logs/` (gitignored).

---

## 1. Exporting Sessions From the Web Dashboard

- **CSV raw data:** Open **Saved Sessions** on the dashboard and click the **Download** icon (`GET /api/sessions/<filename>/download`).
- **Waveform snapshots:** Click **PNG** on either the live chart or the **Saved Session Replay** modal to export a theme-matched `.png` screenshot directly from `<canvas>`.

---

## 2. Archiving Recorded Traces

```bash
# Create a compressed timestamped archive of all CSV traces and JSON sidecars
tar -czf "sniff_backup_$(date +%Y%m%d).tar.gz" logs/rssi_*.csv logs/rssi_*.meta.json
```

---

## 3. Verifying an Archived Session via Offline Replay

```bash
./sniff replay logs/rssi_20261217_120000.csv --speed 10 --no-clear
```

---

## 4. Pruning Old Logs Safely

```bash
# Remove CSV traces older than 14 days
find logs/ -name "rssi_*.csv" -mtime +14 -delete
find logs/ -name "rssi_*.meta.json" -mtime +14 -delete
```
