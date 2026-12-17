# 📡 Sniff Sniff

[![Release](https://img.shields.io/badge/Release-v0.5.0-blue.svg?logo=github)](https://github.com/Niccher/Sniff-Sniff/releases)
[![Status](https://img.shields.io/badge/Status-Active_WIP-orange.svg)](CONTRIBUTING.md)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.12%2B_Stdlib-3776AB.svg?logo=python&logoColor=white)](pyproject.toml)
[![Dependencies](https://img.shields.io/badge/Dependencies-Zero-14b8a6.svg)](pyproject.toml)
[![Web UI](https://img.shields.io/badge/Web_UI-Bootstrap_5.3_Offline-7952B3.svg?logo=bootstrap&logoColor=white)](docs/architecture/overview.md)
[![Sensors](https://img.shields.io/badge/Sensors-Wi--Fi_%C2%B7_ADB_%C2%B7_ESP32--S3-0ea5e9.svg?logo=wifi&logoColor=white)](docs/sensors/laptop-wifi.md)
[![Tests](https://img.shields.io/badge/Tests-61_Passing-brightgreen.svg)](docs/engineering/testing.md)

> [!NOTE]
> **Status: Active Work in Progress (WIP)** — Sniff Sniff is an open-source **hobby & personal passion project** built with clean, zero-dependency engineering so it can **grow from a single laptop RSSI sensor to multi-node room vision and 52-subcarrier CSI imaging**. Fellow coders, RF tinkerers, and contributors are warmly welcome to join in, open issues, and submit Pull/Merge Requests!

A personal, self-hostable, local-first **Wi-Fi-as-a-camera & RF motion vision system**. Sniff Sniff turns everyday 2.4 GHz and 5 GHz Wi-Fi radio ripples from your laptop, your Android phone (over ADB), unconnected neighboring routers, or an ESP32-S3 board into real-time indoor presence & movement detection—complete with an interactive 2D Room Vision floorplan, live `<canvas>` waveforms, CSV replay, and zero third-party installs.

**No login, no cloud, no optical cameras.** Standalone laptop mode binds strictly to `127.0.0.1:8765` by default; LAN access (`0.0.0.0:8765`) for phone browsers is explicit via `--lan`, `./sniff`, `./sniff hybrid`, or `./sniff phone`.

**If you only need to run the system, this page is enough.**  
Software engineers & contributors: [docs/README.md](docs/README.md) · [CONTRIBUTING.md](CONTRIBUTING.md).

---

## 🚀 Hobby Project, Architected to Scale

Sniff Sniff started as a hands-on home Wi-Fi sensing experiment for **solo tinkerers and home labs** who want a transparent, privacy-first RF motion monitor with zero external packages or cloud dependencies. At the same time, its `BaseSensor` → DSP → Fusion → SSE pipeline is architected to grow cleanly across three hardware tiers:

- **Tier 1 (Zero extra hardware — RSSI Vision):** Starts out-of-the-box on any Linux, Windows, or macOS laptop Wi-Fi card plus an optional Android phone over USB/Wi-Fi ADB (`./sniff`), with automatic `/24` LAN phone discovery, hot-attach, and automatic Linux Wi-Fi interface failover.
- **Tier 1+ (Unconnected Multi-Angle & Passive 10 Hz Monitor):** Watch up to 8 unconnected neighboring Wi-Fi routers without disconnecting your internet, or run `sudo ./sniff monitor -c 7` for a pure-Python raw `AF_PACKET` 802.11 Radiotap beacon sniffer with guaranteed managed-mode recovery.
- **Tier 2 (True Subcarrier CSI Camera):** Plug in an ~\$8 **ESP32-S3** over UDP (`--esp32-udp 5566`) or USB serial (`--esp32-serial /dev/ttyUSB0`) to ingest 52-subcarrier OFDM amplitudes directly into the same dashboard—automatically elevating the Chipset Verdict banner to `CSI & RSSI Ready (ESP32-S3)`.
- **Honest Smart-Home Presence & Offline Packaging:** Pairs adaptive median baselines and auto-settle recovery with a configurable **Occupied / Quiet → Clear / Likely Empty** hold timer, plus `./sniff build-pyz` to ship the entire app + vendored Bootstrap 5 UI + docs as a single standalone `sniff-sniff.pyz` file.

---

## 🧭 Repository Topology & External Interactions

This is a **self-contained, single-repository full-stack project**—no sibling repositories, virtualenvs, or `pip install` steps are required to run Sniff Sniff. The Python 3.12 sensor backends, DSP fusion core, local HTTP/SSE server, vendored Bootstrap 5.3.3 + Bootstrap Icons UI, offline `/docs` hub, and `.pyz` zipapp builder all live in this repository.

At runtime, Sniff Sniff interacts with:
1. **Local OS wireless & network interfaces** (`iw`, `/proc/net/wireless`, `ip neigh`, `lspci`, `nmcli`, and optional raw `AF_PACKET` on Linux; `netsh wlan` / `arp -a` on Windows; `wdutil` / `system_profiler` / `arp -a` on macOS).
2. **Optional Android phones on your LAN/USB** via persistent `adb -s <target> shell` telemetry and 3-stage `/24` TCP:5555 + mDNS auto-discovery.
3. **Optional local hardware & alerts** (ESP32-S3 CSI UDP/serial stream, `notify-send` Linux desktop alerts, and user-configured local `http(s)` webhooks).

---

## 🛠️ Tech Stack

| Layer | Technology | What It Does |
|---|---|---|
| **Core Runtime & DSP** | Python 3.12+ Standard Library (`threading`, `subprocess`, `statistics`, `struct`, `socket`, `csv`, `json`) | Zero runtime dependencies—runs `AdaptiveMotionDetector`, `RoomFusionEngine` (with occupancy hold timer), `MultiApWatcher`, and `SessionLogger`. |
| **RF & Network Readers** | Linux `iw` / `/proc/net/wireless` / `AF_PACKET` / `termios`, Windows `netsh`, macOS `wdutil`, Android `adb` | Reads connected RSSI, TX/RX bitrates, retries, nearby APs, passive 802.11 Radiotap beacons, LAN hosts, and ESP32-S3 CSI frames. |
| **HTTP & Live Streaming** | `http.server.ThreadingHTTPServer` + Server-Sent Events (SSE) + JSON REST | Streams `init`, `tick`, `marker`, `topology`, and `watchlist` events with keepalive heartbeats and non-blocking subscriber queues. |
| **Web Dashboard UI** | Bootstrap 5.3.3 + Bootstrap Icons 1.11.3 (vendored locally) + Vanilla ES6 + HTML5 `<canvas>` | 100% offline LAN single-page UI with Dark/Light themes, 2D Room Activity Grid, Plain/Tech presence labels, live Sensitivity Margin Gauge, offline SVG QR, and zero `innerHTML`. |
| **Logging & Packaging** | `logging_utils.py` (`NO_COLOR` ANSI / JSONL / 5 MB rotating / ring buffer) + `zipapp` (`installer.py`) | Structured terminal/file logs feeding `/api/logs`, rootless Linux `.desktop` + user `systemd` installer, and standalone `.pyz` builds. |
| **Documentation Portal** | In-app `docs_renderer.py` (`/docs`), OpenAPI 3.0.3 (`/api/openapi.yaml`), and `mkdocs.yml` | Dual-audience Markdown documentation served both offline inside the app and via Material for MkDocs. |
| **Testing & Quality** | `unittest` / `pytest`, `ruff`, `mypy --strict` | Automated DSP, parser, binary Radiotap, ESP32 CSI, installer, live HTTP/SSE, and Markdown link-integrity test suite (`./sniff test`). |

---

## 🏗️ System & Sensing Architecture

```mermaid
flowchart LR
    subgraph Receivers["RF Receivers - BaseSensor"]
        Lap["LaptopWifiSensor<br/>Linux iw / Win netsh / macOS<br/>Auto Interface Failover"]
        Phn["AndroidAdbSensor<br/>Persistent adb shell<br/>LAN /24 Auto-Discover + Hot-Attach"]
        Esp["Esp32CsiSensor<br/>UDP 5566 or Serial<br/>52-Subcarrier CSI"]
        Watch["MultiApWatcher and Monitor<br/>Unconnected APs 4s<br/>10 Hz Radiotap Beacons"]
    end

    subgraph Core["Sniff Sniff Runtime - Python 3.12 Stdlib"]
        DSP["AdaptiveMotionDetector<br/>Median Baseline · Jitter σ<br/>Hysteresis · Auto-Settle"]
        Fusion["RoomFusionEngine<br/>STILL / MOTION / MULTI_PATH<br/>Occupied to Likely Empty Hold"]
        Log["SessionLogger and Ring Logs<br/>Rotating CSV 10 MB + JSONL<br/>/api/logs Ring Buffer"]
        HTTP["SniffHttpServer :8765<br/>REST · SSE · /docs · OpenAPI"]
    end

    subgraph Clients["Local Viewers and Alerts"]
        Web["Desktop and Phone Browsers<br/>2D Room Grid · Waveforms<br/>Offline QR · 6 Modals"]
        CLI["Terminal CLI Dashboard<br/>ANSI Sparklines + Event Ticker"]
        Alerts["MotionNotifier<br/>notify-send + Local Webhook"]
    end

    Lap --> DSP
    Phn --> DSP
    Esp --> DSP
    Watch --> HTTP
    DSP --> Fusion
    Fusion --> Log
    Fusion --> HTTP
    Fusion --> CLI
    Fusion --> Alerts
    HTTP -->|"HTTP REST + Live SSE"| Web
```

| Component / Process | Network & Port | Interacts With | Purpose |
|---|---|---|---|
| `SniffHttpServer` (`./sniff run`) | `127.0.0.1:8765` (laptop) or `0.0.0.0:8765` (`--lan` / auto-fallback `8765–8780`) | Desktop/phone browsers, `MonitoringRuntime`, `docs_renderer` | Serves single-page dashboard, offline `/docs`, `/api/openapi.yaml`, JSON REST, and SSE event stream. |
| `LaptopWifiSensor` | Local OS NIC (`wlp2s0` / `Wi-Fi` / `en0`) | `iw` / `/proc/net/wireless` / `netsh` / `wdutil` + gateway keepalive ping | Samples live connected RSSI at ~3.3 Hz with automatic Linux secondary-NIC failover. |
| `AndroidAdbSensor` | Local USB or LAN TCP `5555` (`adb`) | Connected Android device (`cmd wifi status`) | Streams phone RSSI over a single persistent `adb shell` with exponential-backoff reconnect. |
| `Esp32CsiSensor` *(optional)* | UDP `0.0.0.0:<port>` or `/dev/ttyUSB*` | ESP32-S3 CSI firmware | Ingests live 52-subcarrier I/Q amplitudes and elevates chipset verdict to CSI-ready. |
| `MonitoringRuntime` & `SessionLogger` | In-process threads + `./logs/` | All sensors, `RoomFusionEngine`, `MotionNotifier` | Coordinates DSP ticks, rotating CSV logs, live hot-attach, and SSE fan-out. |

For deeper diagrams, sequence flows, and STRIDE threat modeling, see [docs/architecture/overview.md](docs/architecture/overview.md) and [docs/architecture/communication.md](docs/architecture/communication.md).

---

## ✨ What's Included (v0.5.0)

- **Interactive 2D Room RF Vision Grid & Link Map** — drag Router, Laptop, Phone, ESP32-S3, and Watched Neighbor AP nodes onto your room floorplan (persisted in `localStorage`), double-click any node to assign a room zone name (e.g., *Front Door*, *Desk*), and watch real-time Fresnel corridors glow emerald or crimson (with Watched APs accurately anchored to Laptop).
- **Honest Smart-Home Presence Labels & Hold Timer** — switch between **Plain Mode** (`Clear / Likely Empty`, `Occupied / Quiet`, `Motion · <Zone>`, `Active Movement`) and **RF Tech Mode** (`STILL`, `MOTION`, `MULTI_PATH_MOTION`), backed by a configurable occupancy hold timer (`1m / 2m / 5m / 10m`, default `2m`) so sitting quietly never falsely flashes "Empty".
- **Live Noise vs. Trigger Sensitivity Margin Gauge** — visually compares your live resting `Max Δ` against the current trigger threshold (`delta_enter`) so you can dial in zero-false-alarm sensitivity in seconds.
- **Chipset Compatibility Verdict & Hardware Stickers** — evaluates whether your adapter is `CSI & RSSI Ready`, `RSSI Ready · No Raw CSI`, or `No Wi-Fi Sensing Card`, and pins tooltip-rich hardware badges to every receiver card.
- **Zero-Restart LAN Phone Auto-Discovery & Hot-Attach** — 3-stage pipeline (online USB/TCP ADB → `adb mdns services` → 64-worker `/24` TCP:5555 probe) available at startup (`./sniff`), CLI (`./sniff find-phone`), and live inside the **Phone Access** modal alongside an **offline SVG QR code**.
- **Unconnected Multi-AP Watcher & 10 Hz Passive Monitor** — watch up to 8 neighboring routers without disconnecting your Wi-Fi, or run `sudo ./sniff monitor -c 7` for raw 802.11 Radiotap beacon capture with automatic managed-mode restoration.
- **Rich Structured Logs, 6 Modals & Dark/Light Theme** — `NO_COLOR`-aware ANSI/JSONL logs (`--log-level`, `--log-json`), 5 MB rotating log files, a **Live System Logs** modal (`/api/logs`), **Saved Session Replay** modal, PNG chart export, custom SVG app icon, and Dark/Light themes.

---

## 🖥️ Pages & Interfaces (Local App)

Once running locally at `http://127.0.0.1:8765/` (or `http://<LAPTOP_LAN_IP>:8765/` with `--lan`):

| Page / Endpoint | Local URL | Purpose |
|---|---|---|
| **Live Dashboard** | `http://127.0.0.1:8765/` | Single-page RF vision UI: 2D Room Grid, waveforms, heatmap, KPIs, controls, LAN inventory, and 6 modals |
| **Offline Docs Hub** | `http://127.0.0.1:8765/docs` | Rendered Markdown documentation hub (Quickstart, Architecture, API, Sensitivity, ESP32 CSI, Troubleshooting) |
| **Live Event Stream** | `GET http://127.0.0.1:8765/api/events` | Server-Sent Events (`init`, `tick`, `marker`, `topology`, `watchlist`) |
| **System Snapshot** | `GET http://127.0.0.1:8765/api/status` | Full JSON state including `build` metadata, `network_card.verdict`, KPIs, thresholds, and history |
| **OpenAPI 3.0 Spec** | `GET http://127.0.0.1:8765/api/openapi.yaml` | Machine-readable OpenAPI 3.0.3 contract specification |
| **Live System Logs** | `GET http://127.0.0.1:8765/api/logs` | Bounded in-memory application log ring buffer (`?level=ALL\|INFO\|MOTION\|WARNING\|ERROR`) |

---

## 📋 Prerequisites

- **Python 3.12+** (standard library only — **0 `pip` packages** required at runtime).
- **Linux (primary):** `iw` (or `/proc/net/wireless`), `ip` (`iproute2`); optional `lspci` (chipset sticker), `nmcli` (nearby AP scans), `notify-send` (desktop alerts).
- **Windows / macOS:** Built-in `netsh` / `arp` (Windows) or `wdutil` / `system_profiler` / `arp` (macOS).
- **Optional Android Phone Receiver:** `adb` (`android-tools-adb`) with USB Debugging or Wireless Debugging enabled on the same Wi-Fi network.
- **Optional Tier 2 CSI:** An ~\$8 ESP32-S3 flashing `esp_wifi_set_csi` over UDP or USB serial ([docs/sensors/esp32-csi.md](docs/sensors/esp32-csi.md)).

---

## 📷 Wi-Fi as a Camera: Sensing Tiers, Room Setup & Sensitivity

Every Wi-Fi router fills your room with 2.4/5 GHz waves. Because the human body absorbs and scatters radio waves, walking through the **Fresnel corridor** between router and receiver produces measurable `3–10 dB` RSSI shifts—no light or line-of-sight camera required.

| Sensing Tier | Hardware Required | What You Can "See" | Out-of-the-Box Support |
|---|---|---|---|
| **Tier 1: RSSI Wi-Fi Vision** | Any Linux, Windows, or macOS Wi-Fi card + optional Android phone (ADB) | Room presence (`Occupied / Quiet` vs `Clear / Likely Empty`), zone tripwires, disturbance intensity (`0–100%`), multi-angle neighbor AP shifts | **Ready immediately** (`./sniff`) |
| **Tier 1+: Passive 10 Hz Monitor** | Monitor-capable Linux card (e.g., Intel 8265, Atheros, USB dongle) | ~10 Hz passive beacon RSSI across **every** router on a channel with zero network connection required | **Built-in** (`sudo ./sniff monitor -c 7`) |
| **Tier 2: Raw CSI Wi-Fi Camera** | ESP32-S3 (~\$8 USB/UDP) or Intel AX200/AX210 | 52+ OFDM subcarrier amplitudes for finer motion and breathing research | **Built-in plugin** (`--esp32-udp 5566`) |

### Quick 3-Minute Sensitivity Calibration
1. **Position stationary receivers:** Place your laptop and phone `2–6 m` from the router so walking paths cross between them; drag the nodes on the **2D Room Grid** to match and double-click to name each zone.
2. **Check quiet noise floor:** Click **Recalibrate** and stay still for 20 seconds—watch the **Live Noise vs. Trigger Margin** bar (a quiet room usually stays under `Δ ≤ 1.0 dB`, `σ ≤ 0.5 dB`).
3. **Walk test:** Drop a quick marker, walk across each corridor, and set **Delta Δ** roughly halfway between your quiet noise floor and your walk peak (full walkthrough in [docs/user/sensitivity-and-room-setup.md](docs/user/sensitivity-and-room-setup.md)).

---

## 📦 Installation & One-Command Run

### Option A — `git clone` (Recommended for Operators & Developers)

```bash
git clone https://github.com/Niccher/Sniff-Sniff.git
cd "Sniff Sniff"
./sniff doctor             # Verify Wi-Fi chipset verdict, ADB phone, LAN IP & UFW hint
./sniff run --lan --open   # Launch dashboard on LAN and open your browser
```

### Option B — Downloadable Release Bundle (`v0.5.0`) or Linux Background Service

Download the pre-packaged release from **GitHub → Releases (`v0.5.0`)**, or build all downloadable bundles locally with `./sniff build-release`:

| Downloadable File (`dist/`) | Approx. Size | Best For | How to Run |
|---|---|---|---|
| `sniff-sniff-v0.5.0.pyz` | ~370 KB | Linux, macOS, Windows (Python 3.12+) | `python3 sniff-sniff-v0.5.0.pyz run --lan --open` |
| `sniff-sniff-v0.5.0-portable.tar.gz` | ~380 KB | Linux & macOS | Extract → `./run-sniff-sniff.sh` |
| `sniff-sniff-v0.5.0-portable.zip` | ~390 KB | Windows & macOS | Unzip → double-click `run-sniff-sniff.bat` |
| `SHA256SUMS.txt` | <1 KB | Integrity verification | `sha256sum -c SHA256SUMS.txt` |

```bash
# Build all downloadable v0.5.0 artifacts locally into dist/
./sniff build-release

# Or install a rootless Linux desktop launcher and auto-start user systemd service
./sniff install-service --desktop --systemd --dry-run
./sniff install-service --desktop --systemd
```

### Everyday Mode Shortcuts
```bash
./sniff                    # Auto mode (Laptop + auto-discovered Android phone on LAN :8765)
./sniff laptop             # Standalone laptop-only (loopback 127.0.0.1:8765, zero ADB)
./sniff phone              # Standalone Android phone-only via USB/Wi-Fi ADB (0.0.0.0:8765)
./sniff hybrid             # Dual-path Laptop + Phone room vision (0.0.0.0:8765)
./sniff find-phone         # Scan local /24 subnet on TCP:5555 & mDNS to connect ADB phone
./sniff scan               # Scan nearby 2.4/5 GHz Wi-Fi routers without connecting
sudo ./sniff monitor -c 7  # Passive 10 Hz 802.11 Radiotap beacon sniffer (auto-restores Wi-Fi)
./sniff cli --mode auto    # Color-coded terminal sparklines + live event ticker
./sniff replay logs/rssi_*.csv --web  # Replay saved CSV traces in the web UI
./sniff build-release      # Build downloadable .pyz, .tar.gz, .zip & SHA256SUMS.txt
./sniff test               # Run the automated unit, API & docs link-integrity test suite
```

> **Clean Shutdown Summary:** Pressing `Ctrl+C` in either `./sniff run` or `./sniff cli` prints a full session summary showing total runtime, motion triggers, active time, receivers monitored, ADB/LAN/Wi-Fi instances discovered, and saved CSV/log file paths.

---

## 🛡️ Safety Defaults, Privacy & Configuration

- **Loopback-first boundary:** `./sniff laptop` binds `127.0.0.1:8765`. LAN exposure (`0.0.0.0:8765`) is explicit via `--lan`, `./sniff`, `./sniff hybrid`, or `./sniff phone` (allow only your local subnet in UFW: `sudo ufw allow from <YOUR_SUBNET> to any port 8765 proto tcp`).
- **Injection & path-traversal hardened:** All subprocess calls use argument lists (`shell=False`) with strict regex validation on interfaces, BSSIDs, ADB targets, and webhook URLs; static assets and CSV downloads enforce strict root containment.
- **Authorized use only:** Use Sniff Sniff strictly on your own hardware and home/authorized networks.

| File / Directory | Tracked in Git? | Purpose & Privacy Handling |
|---|---|---|
| `logs/` (`rssi_*.csv`, `sniff_app.log`, `*.meta.json`) | **No** (`.gitignore`d) | Local RSSI traces and rotating app logs never leave your machine or get committed. |
| `dist/` (`sniff-sniff.pyz`) | **No** (`.gitignore`d) | Locally built portable zipapp bundles. |
| `tests/fixtures/sample_session.csv` | Yes (synthetic fixture) | Anonymized 14-row synthetic trace used for deterministic CI tests. |
| Browser `localStorage` (`sniff_*_v1`) | Local browser only | Stores theme, Plain/Tech label preference, 2D node layout, and custom zone names. |

| CLI Flag | Default | Purpose |
|---|---|---|
| `--mode` | `auto` | Receiver mode: `auto`, `laptop`, `phone`, or `hybrid`. |
| `--lan` / `--port` | `false` / `8765` | Expose dashboard on `0.0.0.0` (auto-falls back to `8766–8780` if busy). |
| `--delta-thresh` / `--std-thresh` | `2.5` / `1.2` dB | Override motion entry thresholds (also live-tunable via UI sliders). |
| `--occupancy-hold` | `120` s | Seconds to hold `Occupied / Quiet` after motion before showing `Clear / Likely Empty`. |
| `--log-level` / `--log-json` | `info` / `false` | Control log verbosity (`-v` debug, `-q` warning) or emit machine-readable JSONL. |
| `--esp32-udp` / `--esp32-serial` | unset | Attach live ESP32-S3 52-subcarrier CSI stream over UDP or serial. |

Full configuration reference: [docs/user/configuration.md](docs/user/configuration.md).

---

## 🔧 Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| Phone browser cannot load `http://<IP>:8765` | Linux UFW firewall blocking port `8765` | Run `sudo ufw allow from <YOUR_SUBNET> to any port 8765 proto tcp` (exact subnet shown in `./sniff doctor`). |
| False motion alerts when room is still | Co-channel neighbor noise or tight `Δ` threshold | Watch **Live Noise vs. Trigger Margin** and raise `Delta Δ` to `3.0–4.0 dB` or click **Recalibrate**. |
| `adb` cannot find phone over Wi-Fi | Wireless ADB port `5555` not enabled or different subnet | Connect USB once → `adb tcpip 5555` → run `./sniff find-phone` (or click **Scan LAN & Attach Phone**). |
| Port `8765` already in use | Another process bound to `:8765` | Sniff Sniff auto-binds the next free port (`8766–8780`) and prints the active URL. |
| Wi-Fi stayed in monitor mode after crash | Hard `SIGKILL` during `sudo ./sniff monitor` | Restore managed mode via `sudo ip link set <iface> down && sudo iw dev <iface> set type managed && sudo ip link set <iface> up`. |

More fixes: [docs/user/troubleshooting.md](docs/user/troubleshooting.md).

---

## 🤝 Repository Files, Contributing & License

We love fellow coders and RF enthusiasts jumping in! Whether you want to add a new sensor plugin, tune DSP profiles, improve the 2D Room Grid, or expand docs, start with the standard repository files below:

| File / Directory | Purpose |
|---|---|
| [LICENSE](LICENSE) | **MIT License** — free to use, modify, and share. |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Local development setup, coding standards, tests, and PR guidelines. |
| [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) | Community standards and responsible RF experimentation pledge. |
| [SECURITY.md](SECURITY.md) | Loopback/LAN trust boundary, supported versions (`0.5.x`), and vulnerability reporting. |
| [CHANGELOG.md](CHANGELOG.md) | Semantic version release history. |
| [pyproject.toml](pyproject.toml) | PEP 621 package metadata, zero runtime dependencies, `ruff` & `mypy --strict` config. |
| [mkdocs.yml](mkdocs.yml) | Material for MkDocs configuration for the engineering documentation portal. |
| [docs/README.md](docs/README.md) | Full engineering documentation (architecture, API contract, OpenAPI, sensors, ADRs, runbooks). |

### Branching Model

- **`main`** — stable release branch.
- **`dev`** — active integration branch for new features and contributor Pull/Merge Requests (or short-lived feature branches targeting `main`/`dev`).

Tests: `./sniff test` (zero external dependencies).
