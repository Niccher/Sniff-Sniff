# Runbook: Service Operations & Wi-Fi Recovery

Standard operating procedures for managing the Sniff Sniff background service and recovering Linux Wi-Fi interfaces.

---

## 1. Managing the User `systemd` Service

Sniff Sniff runs rootlessly under `~/.config/systemd/user/sniff-sniff.service`:

```bash
# Check live status and active port
systemctl --user status sniff-sniff.service

# Follow live logs
journalctl --user -u sniff-sniff.service -f

# Graceful restart (after git pull or config updates)
systemctl --user restart sniff-sniff.service

# Stop or uninstall completely
systemctl --user stop sniff-sniff.service
./sniff uninstall-service
```

---

## 2. Checking Application Logs Without Restarting

- **Web UI:** Click **Logs** in the top navigation bar (`GET /api/logs`) and filter by `MOTION`, `WARNING`, or `ERROR`.
- **Disk logs:** Rotating files live at `logs/sniff_app.log` (or `logs/sniff_app.jsonl` when `--log-json` is active), capped at `5 MB × 3` backups.

---

## 3. Recovering Wi-Fi After an Unclean `sudo ./sniff monitor` Termination

If `sudo ./sniff monitor` was terminated abnormally with `SIGKILL` (`kill -9`) and your wireless adapter remains in `monitor` mode:

```bash
# 1. Inspect current interface type
iw dev

# 2. Switch back to managed mode (replace wlp2s0 if different)
sudo ip link set wlp2s0 down
sudo iw dev wlp2s0 set type managed
sudo ip link set wlp2s0 up

# 3. Reconnect via NetworkManager
sudo systemctl restart NetworkManager
```

---

## 4. Resetting Stuck Wireless ADB Connections

If your Android phone stops reporting RSSI over TCP ADB:
```bash
adb kill-server
adb start-server
./sniff find-phone
```
Or click **Scan LAN & Attach Phone** inside the **Phone Access** modal to reconnect and hot-attach live.
