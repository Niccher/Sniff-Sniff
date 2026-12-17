# Sniff Sniff — Using Wi-Fi as a Camera & RF Motion Vision System

> **Turn everyday Wi-Fi signals into a zero-camera, privacy-first indoor motion and presence vision system—running completely offline on your laptop and Android phone with zero third-party installs.**

Every Wi-Fi router continuously fills your room with 2.4 GHz and 5 GHz radio waves that bounce off walls, furniture, and people. Because the human body is mostly water, walking through or near the signal path (**Fresnel zone**) absorbs and scatters those radio waves—creating measurable ripples in signal strength and link telemetry. **Sniff Sniff** captures those ripples from your laptop, your Android phone (over ADB), and even **unconnected neighboring routers**, runs adaptive digital signal processing in real time, and renders a live single-page visual dashboard for desktop and mobile browsers.

---

## 1. How Wi-Fi Works as a Camera (Two Sensing Tiers)

Sniff Sniff automatically inspects your Wi-Fi chipset at startup and displays a clear **Chipset Compatibility Verdict** in both the web dashboard and `./sniff doctor`:

| Sensing Tier | Hardware Required | What You Can "See" | Out-of-the-Box Support |
| :--- | :--- | :--- | :--- |
| **Tier 1: RSSI Wi-Fi Vision** *(Built-in)* | Any standard Linux, Windows, or macOS Wi-Fi card + optional Android phone via ADB | Room presence, walking tripwire, multi-path zone activity (`Laptop` vs. `Phone`), disturbance intensity (`0–100%`), and multi-angle neighboring AP shifts | **Ready immediately** (zero extra hardware) |
| **Tier 1+: Passive 10 Hz Monitor Mode** | Monitor-capable Linux card (e.g., Intel 8265, Atheros, USB adapters) | ~10 Hz passive beacon RSSI across **every** router on a channel with zero network connection required | **Built-in** (`sudo ./sniff monitor -c 7`) |
| **Tier 2: Raw CSI Wi-Fi Camera** *(Built-in Plugin)* | ESP32-S3 (~\$8 USB/UDP) or Intel AX200 / AX210 (PicoScenes) | 52–256 subcarrier amplitude + phase for fine gesture, breathing, and spatial imaging | **Built-in** (`--esp32-udp 5566` / `--esp32-serial`) |

If your adapter is RSSI-only (such as an Intel Wireless-AC 8265 or stock unrooted Android phone) or no Wi-Fi card is present (e.g., wired Ethernet desktop), Sniff Sniff clearly reports the exact verdict and upgrade guidance instead of failing silently.

---

## 2. Physical Room Setup (Positioning Your Wi-Fi Camera)

Unlike an optical camera that needs light and direct line-of-sight, a Wi-Fi RF sensor "sees" disturbances anywhere inside the **Fresnel zone**—the football-shaped radio corridor between your router and each receiver:

```text
                    ┌────────────────────┐
                    │   Wi-Fi Router     │
                    │    (Transmitter)   │
                    └────┬──────────┬────┘
                         │          │
       Fresnel Path A    │  Person  │    Fresnel Path B
       (Laptop -43 dBm)  │  walks   │    (Phone -49 dBm)
                         │  here!   │
                         ▼          ▼
                ┌────────────┐  ┌────────────┐
                │   Laptop   │  │   Phone    │
                │  (wlp2s0)  │  │   (ADB)    │
                └────────────┘  └────────────┘
```

* **Keep receivers stationary:** Place your laptop and phone on stable desks/tables `2–6 meters` from the router so walking paths cross between them.
* **Two-zone spatial awareness:** Placing your laptop on one side of the room and your Android phone across the room creates two independent RF tripwires (`MOTION` on one path vs. `MULTI_PATH_MOTION` across the room).
* **Multi-angle sensing without connecting:** Use the **Nearby Wi-Fi Networks → Watch** toggle to monitor neighboring routers in adjacent rooms or floors for additional sensing angles.

---

## 3. Zero-Config Out-of-the-Box Quickstart

Requires **Python 3.12+** only—zero `pip install`, zero virtualenvs, zero external CDN dependencies:

```bash
# 1. Start immediately in Auto Mode (Laptop + auto-discovered Android phone on LAN)
./sniff

# 2. Launch and automatically open your default browser
./sniff run --lan --open

# 3. Check your Wi-Fi chipset verdict, ADB phones, LAN IP, and firewall status
./sniff doctor
```

### Everyday Mode Shortcuts
```bash
./sniff laptop             # Standalone laptop-only Wi-Fi vision (127.0.0.1:8765, zero ADB)
./sniff phone              # Standalone Android phone-only via USB/Wi-Fi ADB (0.0.0.0:8765)
./sniff hybrid             # Dual-path Laptop + Phone room vision (0.0.0.0:8765)
./sniff find-phone         # Scan local /24 subnet on port 5555 & mDNS to connect ADB phone
./sniff scan               # Scan nearby 2.4/5 GHz Wi-Fi routers without connecting
sudo ./sniff monitor -c 7  # Passive 10 Hz 802.11 Radiotap beacon sniffer (auto-restores Wi-Fi)
./sniff cli --mode auto    # Color-coded terminal dashboard + live event ticker
./sniff replay logs/rssi_*.csv --web  # Replay recorded traces in the web UI
./sniff install-service --desktop --systemd  # Add Linux app launcher / background service
./sniff build-pyz          # Build standalone portable dist/sniff-sniff.pyz bundle
./sniff test               # Run the full automated unit & API test suite (56 tests)
```

### Out-of-the-Box Reliability Safeguards
* **Automatic LAN Phone Discovery:** If no phone is listed in `adb devices`, `./sniff` automatically checks `adb mdns services` and runs a fast ~1.5s parallel `/24` TCP:5555 probe (`--no-adb-discover` to disable on public/office networks).
* **Automatic Port Fallback:** If port `8765` is busy, Sniff Sniff automatically binds the next available port (`8766–8780`) and prints the exact URLs.
* **Graceful Standby Mode:** Even on a wired desktop with no Wi-Fi card and no phone connected yet, `./sniff` still opens the dashboard cleanly so you can hot-attach a phone live or inspect saved CSV logs.
* **Phone Browser Access:** Open `http://<LAPTOP_LAN_IP>:8765` on your phone, or click **Phone Access** in the top bar and scan the built-in **offline SVG QR code** with your phone camera.

---

## 4. Architectural Plan

Sniff Sniff follows a strict layered pipeline where hardware readers, signal processing, room fusion, persistence, and presentation are fully decoupled:

```text
┌──────────────────────────────────────────────────────────────────────────────┐
│                         RF RECEIVER LAYER (BaseSensor)                       │
│  ┌────────────────────┐ ┌────────────────────┐ ┌───────────────────────────┐ │
│  │ LaptopWifiSensor   │ │ AndroidAdbSensor   │ │ MultiApWatcher / Monitor  │ │
│  │ Linux iw / procfs  │ │ Persistent adb sh  │ │ Unconnected APs (4s scan) │ │
│  │ Win netsh / macOS  │ │ Auto-discover+Hot  │ │ & 10 Hz Radiotap Beacons  │ │
│  └─────────┬──────────┘ └─────────┬──────────┘ └─────────────┬─────────────┘ │
└────────────┼──────────────────────┼──────────────────────────┼───────────────┘
             └──────────────────────┼──────────────────────────┘
                                    ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│                    SIGNAL PROCESSING & FUSION CORE (DSP)                     │
│  • AdaptiveMotionDetector: rolling median baseline, short-term jitter (σ),   │
│    hysteresis cooldown, AP BSSID roam reset, and auto-settle re-locking      │
│  • RoomFusionEngine: multi-path room state (STILL / MOTION / MULTI_PATH),    │
│    disturbance intensity (0–100%), KPI counters, and experiment markers      │
│  • MotionNotifier: debounced desktop (`notify-send`) & local HTTP webhooks   │
└───────────────┬──────────────────────────────────────────┬───────────────────┘
                ▼                                          ▼
┌───────────────────────────────┐        ┌─────────────────────────────────────┐
│  PERSISTENCE (SessionLogger)  │        │  LOCAL HTTP + SSE SERVER (:8765)    │
│  • Rotating CSV logs (10 MB)  │        │  • GET / (Single-Page Bootstrap 5)  │
│  • Dynamic hot-attach rolling │        │  • GET /docs (Markdown Docs Hub)    │
│  • Path-safe replay reader    │        │  • GET /api/events (Live SSE)       │
└───────────────────────────────┘        │  • REST: /status /network /scan     │
                                         │    /watchlist /adb/discover /marker │
                                         └─────────────────────────────────────┘
```

### Repository Structure
```text
sniff-sniff/
├── sniff                          # Zero-config one-command executable launcher
├── pyproject.toml                 # PEP 621 package metadata, ruff & mypy strict config
├── CHANGELOG.md                   # Semantic version release history
├── docs/
│   ├── architecture.md            # Deep engineering guide, DSP math, REST/SSE reference
│   ├── esp32_csi.md               # ESP32-S3 52-subcarrier CSI UDP/Serial setup guide
│   └── troubleshooting.md         # Wireless ADB, UFW firewall, Android HAL & tuning guide
├── src/sniff_sniff/
│   ├── config.py                  # Typed AppConfig & DetectorProfile presets
│   ├── versioning.py              # App version, API version, live Git commit hash & date
│   ├── logging_utils.py           # Wall-clock ANSI/JSONL logs, MOTION level & ring buffer
│   ├── installer.py               # Linux .desktop/systemd installer & portable .pyz builder
│   ├── doctor.py                  # Hardware, ADB, LAN IP, and UFW readiness diagnostics
│   ├── network_info.py            # NIC specs, SensingVerdict, stickers, LAN ARP discovery
│   ├── alerts.py                  # Debounced desktop & local webhook motion notifier
│   ├── runtime.py                 # Sensor orchestration, live hot-attach, SSE pub/sub
│   ├── cli.py                     # Subcommands: run, cli, doctor, find-phone, scan, monitor, install-service, build-pyz
│   ├── dsp/                       # detector.py (AdaptiveMotionDetector) & fusion.py
│   ├── sensors/                   # base, laptop (auto-failover), android_adb, adb_discover,
│   │                              # ap_watcher, scanner, monitor_beacon, esp32_csi, replay
│   ├── storage/                   # Rotating CSV SessionLogger & path-safe session loader
│   └── web/                       # ThreadingHTTPServer, docs_renderer.py, favicon.svg & static UI
└── tests/                         # 56 zero-dependency unit & live HTTP/SSE tests
```

---

## 5. Tech Stack

| Layer | Technology Choice | Engineering Rationale |
| :--- | :--- | :--- |
| **Core Runtime** | **Python 3.12+ Standard Library** (`threading`, `subprocess`, `statistics`, `struct`, `socket`, `csv`, `json`) | Zero `pip` dependencies—clones and runs immediately on any host with zero build friction |
| **Linux RF Telemetry** | `iw`, `/proc/net/wireless`, `ip neigh`, `lspci`, `nmcli`, raw `AF_PACKET` (`ETH_P_ALL`) | Direct kernel telemetry for connected RSSI, TX/RX bitrates, retries, LAN hosts, and passive 802.11 Radiotap beacons |
| **Cross-Platform RF** | Windows `netsh wlan` / `arp -a` · macOS `wdutil` / `system_profiler` / `arp -a` | Portable parsers behind `BaseSensor` with wired Ethernet default-route fallback |
| **Mobile Receiver** | **Android ADB** (`adb shell cmd wifi status`, `adb mdns services`, TCP `5555` probe) | Persistent single-shell stream avoids process-spawn latency; zero Android APK required |
| **Web Transport** | `http.server.ThreadingHTTPServer` + **Server-Sent Events (SSE)** + JSON REST | Native browser auto-reconnect, keepalive heartbeats, and non-blocking per-client queues |
| **Frontend UI** | **Bootstrap 5.3.3 + Bootstrap Icons 1.11.3** (vendored locally) + **Vanilla ES6** + **HTML5 `<canvas>`** | 100% offline LAN operation, native Dark/Light theme, crisp 60fps waveforms, pure-JS SVG QR code, zero `innerHTML` |
| **In-App Docs** | Custom zero-dependency **Markdown → Bootstrap HTML** renderer (`docs_renderer.py`) | Serves `/docs` straight from real `README.md` / `docs/*.md` / `CHANGELOG.md`—single source of truth |
| **Quality & CI** | `unittest` / `pytest`, `ruff`, `mypy --strict`, GitHub Actions (`.github/workflows/ci.yml`) | Deterministic DSP, parser, binary Radiotap, security, and live SSE regression testing |

---

## 6. Adaptive DSP Tuning Defaults

Each receiver class loads a tuned `DetectorProfile` automatically (adjustable live via sliders or `--delta-thresh` / `--std-thresh`):

| Profile | Warmup | Enter Motion (`Δ` / `σ`) | Exit Hysteresis (`Δ` / `σ`) | Auto-Settle Recovery | Stale Timeout |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Laptop (`LAPTOP_PROFILE`)** | 8 samples | `2.5 dB` / `1.2 dB` | `1.5 dB` / `0.8 dB` (`1.0s` hold) | `4.0s` flat plateau | `4.5s` |
| **Android ADB (`ANDROID_ADB_PROFILE`)** | 6 samples | `2.5 dB` / `1.2 dB` | `1.5 dB` / `0.8 dB` (`1.2s` hold) | `6.5s` flat plateau | `6.0s` |
| **Unconnected AP (`WATCHLIST_PROFILE`)** | 3 sweeps | `3.0 dB` / `1.5 dB` | `1.8 dB` / `0.9 dB` (`4.0s` hold) | `16.0s` flat plateau | `20.0s` |

* **Why Auto-Settle matters:** If you move your phone to another table or leave a door open, the resting RSSI shifts to a new baseline. Instead of getting stuck in `MOTION` forever, `AdaptiveMotionDetector` smoothly re-locks the baseline once jitter remains flat (`σ ≤ 0.45 dB`).
* **Why BSSID Roam Reset matters:** If your laptop or phone roams to another mesh node or access point, the rolling buffer resets cleanly to `CALIBRATING` so AP handoffs never create false alarms.

---

## 7. Dashboard Capabilities

* **2D Room Activity Grid ("Wi-Fi Camera" Canvas):** Interactive draggable room map of Router, Laptop, Phone, ESP32-S3, and Watched AP nodes with real-time glowing Fresnel-zone ellipses saved in `localStorage` (toggleable with the compact Link List view).
* **Chipset Compatibility Banner & Custom App Icon:** Clearly reports `CSI & RSSI Ready`, `RSSI Ready · No Raw CSI`, or `No Wi-Fi Sensing Card`, paired with a custom Wi-Fi radar-lens browser tab & `.desktop` SVG icon.
* **Dark & Light Theme Switcher:** Persisted in `localStorage` across `/` and `/docs`, with theme-aware `<canvas>` waveforms, room floorplan, and PNG exports.
* **Hardware Stickers & 6 Live Modals:** Hover-safe tooltip badges plus **NIC Details**, **Phone Access + Offline QR + Live Hot-Attach**, **Deep Sensor Telemetry**, **Drop Experiment Marker**, **Saved Session Replay**, and **Live System Logs** (`/api/logs`).
* **Rich Structured CLI Logs & Rotating Files:** Millisecond wall-clock timestamps, `NO_COLOR`-aware ANSI badges (`--log-level`, `-v`, `-q`, `--log-json`, `--log-http`), and 5 MB rotating logs in `logs/`.

---

## 8. Cross-Platform Support & Requirements

| Platform | Live Laptop Wi-Fi | Android Phone (ADB) | LAN Discovery | Passive Monitor Mode |
| :--- | :--- | :--- | :--- | :--- |
| **Linux** *(primary)* | `iw` / `/proc/net/wireless` | USB & Wi-Fi ADB + auto `/24` discovery | `ip neigh` (Wi-Fi & Ethernet fallback) | Supported (`sudo ./sniff monitor`) |
| **Windows** | `netsh wlan show interfaces` | USB & Wi-Fi ADB + auto `/24` discovery | `arp -a` | Linux-only |
| **macOS** | `wdutil` / `system_profiler` | USB & Wi-Fi ADB + auto `/24` discovery | `arp -a` | Linux-only |

* **Firewall tip for phone access on Linux (UFW):**
  ```bash
  sudo ufw allow from <YOUR_SUBNET> to any port 8765 proto tcp
  ```
* **Optional desktop/webhook motion alerts:**
  ```bash
  ./sniff run --lan --notify --webhook http://127.0.0.1:8123/api/webhook/rf_motion --alert-cooldown 15
  ```

---

## 9. Live REST & SSE API Snapshot

| Endpoint | Method | Purpose |
| :--- | :--- | :--- |
| `/api/events` | `GET` | Server-Sent Events (`init`, `tick`, `marker`, `topology`, `watchlist`) |
| `/api/status` | `GET` | Full state snapshot including `build` metadata, KPIs, stickers, and `network_card.verdict` |
| `/api/network?sweep=0\|1` | `GET` | Local NIC telemetry, chipset verdict, ADB devices, and LAN neighbor hosts |
| `/api/adb/discover` | `POST` | Runs 3-stage LAN ADB discovery and hot-attaches newly discovered phone(s) live |
| `/api/scan` | `GET` | On-demand nearby 2.4/5 GHz Wi-Fi AP scan with co-channel overlap warnings |
| `/api/watchlist` | `GET` / `POST` | Inspect or toggle watched unconnected neighboring APs (`add`, `remove`, `clear`) |
| `/api/config` | `POST` | Live-tune `delta_enter` and `std_enter` motion thresholds |
| `/api/marker` | `POST` | Drop a named vertical bookmark onto the live chart and event timeline |
| `/api/logs` | `GET` | Live bounded application log ring buffer (`?level=ALL\|INFO\|MOTION\|WARNING\|ERROR`) |
| `/api/sessions` | `GET` | List, plot, or download recorded CSV traces |

---

## 10. ESP32-S3 CSI Upgrade & Portable Packaging

* **ESP32-S3 52-Subcarrier CSI Plugin (Built-in):** Stream live OFDM subcarriers from an ~\$8 ESP32-S3 over UDP (`./sniff run --esp32-udp 5566`) or USB serial (`./sniff run --esp32-serial /dev/ttyUSB0`)—automatically elevating the Chipset Verdict to `CSI & RSSI Ready (ESP32-S3)`. See [ESP32-S3 CSI Guide](docs/esp32_csi.md).
* **Single-File Portable Zipapp & Background Service:** Run `./sniff build-pyz` to build one portable `dist/sniff-sniff.pyz` (`python3 sniff-sniff.pyz`), or `./sniff install-service --desktop --systemd` for a Linux app launcher and auto-start user service.

---

## 11. Security, Privacy & Legal Notice

* **Local-First & Loopback-Safe:** Standalone `--mode laptop` binds `127.0.0.1` by default; LAN exposure (`0.0.0.0`) is explicit via `--lan`, `--mode hybrid`, or `--mode phone`.
* **Injection & Traversal Hardened:** No `shell=True` subprocess calls; strict regex validation on interfaces, BSSIDs, ADB targets, and webhook URLs; strict path containment on `/vendor/` and `/api/sessions/`.
* **Private Data Never Committed:** `.gitignore` excludes `logs/`, `*.csv` (except `tests/fixtures/*.csv`), `*.meta.json`, `*.pcap*`, and `.env*`.
* **Authorized Use Only:** Use Sniff Sniff strictly on your own hardware and home/authorized networks.

---

## 12. Further Reading

* [Architecture & Full REST/SSE API Reference](docs/architecture.md)
* [ESP32-S3 Subcarrier CSI Plugin Guide](docs/esp32_csi.md)
* [Troubleshooting (Wireless ADB, UFW Firewall, Sensitivity Tuning)](docs/troubleshooting.md)
* [Release Changelog](CHANGELOG.md)
