# Communication & Streaming Protocols

This document maps every transport boundary inside **Sniff Sniff**—from browser SSE streams to persistent Android ADB shells and ESP32-S3 UDP packets.

---

## 1. Protocol Matrix

| From | To | Transport | Auth / Boundary | Default Endpoint | Notes |
|---|---|---|---|---|---|
| Browser (Desktop / Phone) | `SniffHttpServer` | HTTP/1.1 JSON REST | Loopback (`127.0.0.1`) or LAN (`0.0.0.0`) | `http://<host>:8765/api/*` | Relative URLs in `app.js`; no hardcoded IP. |
| Browser | `SniffHttpServer` | Server-Sent Events (`text/event-stream`) | Same as HTTP | `GET /api/events` | Per-client bounded `queue.Queue(maxsize=40)`, `: keepalive` heartbeats, browser auto-reconnect. |
| `LaptopWifiSensor` | Linux Kernel / OS | Subprocess (`iw`, `netsh`, `wdutil`) or `/proc/net/wireless` | Local user privileges | Local NIC | `shell=False`; falls back to secondary wireless NIC after 4 consecutive misses. |
| `AndroidAdbSensor` | Android Phone | Persistent `adb -s <target> shell` over USB or TCP:5555 | ADB RSA keypair | `<phone_ip>:5555` or USB serial | Single persistent shell loop avoids per-tick process spawn overhead; cleans up keepalive ping via shell `trap`. |
| `Esp32CsiSensor` | ESP32-S3 Board | UDP datagrams or Linux serial (`termios` 115200 8N1) | Local LAN / USB | `UDP :5566` or `/dev/ttyUSB0` | Accepts Espressif `CSI_DATA,...` CSV or compact JSON packets. |
| `MonitorBeaconSniffer` | Linux Kernel | Raw `AF_PACKET` (`ETH_P_ALL`) | Root (`sudo`) | Monitor-mode NIC | Pure-Python binary Radiotap + 802.11 Management Beacon/Probe Response parser. |
| `MotionNotifier` | Local Webhook / Desktop | HTTP POST / `notify-send` | Validated `http(s)` URL | User-configured | Debounced via `--alert-cooldown` (`15s` default). |

---

## 2. Sequence: Dashboard Connect & Live SSE Streaming

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser UI
    participant S as SniffHttpServer
    participant R as MonitoringRuntime
    participant F as RoomFusionEngine

    B->>S: GET / with cache-busted asset version
    S-->>B: 200 text/html Bootstrap 5 + Canvas UI
    B->>S: GET /api/events Accept text/event-stream
    S->>R: subscribe queue maxsize 40
    S->>R: get_status snapshot
    S-->>B: event init build, thresholds, verdict, history, stickers
    loop Every 0.30s tick
        R->>F: ingest sensor samples and build_snapshot
        R-->>S: fan-out tick to subscriber queues
        S-->>B: event tick room_state, presence_state, quiet_for_s, sensors, kpis
    end
    B->>S: POST /api/config delta_enter 3.0, occupancy_hold_s 300
    S->>R: update_thresholds
    S-->>B: 200 ok true, updated thresholds and hold timer
```

---

## 3. Sequence: Zero-Restart LAN Phone Discovery & Live Hot-Attach

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser Phone Modal
    participant S as SniffHttpServer
    participant R as MonitoringRuntime
    participant D as adb_discover
    participant P as Android Phone 5555

    B->>S: POST /api/adb/discover
    S->>R: discover_and_attach_phones active_probe true
    R->>D: Stage 1 adb devices · Stage 2 mdns · Stage 3 /24 TCP 5555
    D->>P: TCP probe and adb connect phone_ip:5555
    P-->>D: Connected TECNO CM6
    R->>R: Start AndroidAdbSensor, register detector, roll CSV part-file
    R-->>B: SSE event topology updated mode and sensor_stickers
    S-->>B: 200 ok true, attached sensors and adb_devices
```

---

## 4. SSE Event Frame Reference

Every SSE message uses standard `event: <name>\ndata: <json>\n\n` framing:

| Event Name | Trigger | Payload Summary |
|---|---|---|
| `init` | Immediately on `GET /api/events` connect | Full `get_status()` payload (`build`, `mode`, `thresholds`, `kpis`, `network_card`, `history`, `markers`, `events`, `watchlist`). |
| `tick` | Every `interval_s` (`0.30s`) | `RoomSnapshot` (`room_state`, `presence_state`, `presence_label`, `quiet_for_s`, `occupancy_hold_s`, `intensity`, `sensors[]`, `latest_event`, `kpis`). |
| `marker` | `POST /api/marker` | Named vertical chart bookmark (`elapsed_s`, `note`, `timestamp`, `event`). |
| `topology` | Live phone hot-attach | Updated `mode`, `sensor_stickers`, and `attached_label`. |
| `watchlist` | `POST /api/watchlist` or 4s neighbor sweep | Array of watched unconnected APs (`bssid`, `ssid`, `rssi`, `baseline`, `delta`, `state`). |
