# Threat Model & Security Controls (STRIDE)

Sniff Sniff is a **personal, local-first home-network utility** with no built-in user authentication. This threat model documents its network boundaries, privilege surfaces, and code-level mitigations.

---

## 1. Trust Boundaries

1. **Loopback Boundary (`127.0.0.1:8765`):** Default for `./sniff laptop`. Only local processes on the laptop can connect.
2. **Home LAN Boundary (`0.0.0.0:8765`):** Opt-in via `--lan`, `./sniff`, `hybrid`, or `phone`. Any device on the local Wi-Fi subnet allowed through UFW can view telemetry, trigger scans, tune thresholds, and download CSV logs.
3. **ADB Transport Boundary (USB / `TCP:5555`):** Android Wireless Debugging / `adb tcpip 5555` exposes shell access to the phone from any host on the same LAN while enabled.
4. **Root Privilege Boundary (`sudo ./sniff monitor`):** Only required for raw `AF_PACKET` passive 802.11 Radiotap capture; regular web/CLI operation runs completely unprivileged.

---

## 2. STRIDE Threat Matrix

| Category | Threat Vector | Impact | Implemented Mitigation |
|---|---|---|---|
| **Spoofing** | Unauthorized device on untrusted Wi-Fi connects to `:8765` or phone `TCP:5555` | Access to room occupancy status or phone ADB shell | Loopback default in `laptop` mode; UFW subnet-scoped rule hints in `doctor` and UI; `--no-adb-discover` flag for untrusted networks; explicit warning in `SECURITY.md`. |
| **Tampering** | Command injection via malicious `--interface`, `--adb-target`, or BSSID strings | Arbitrary shell execution on host or phone | Zero `shell=True` subprocess invocations; strict regex allowlists (`INTERFACE_NAME_RE`, `ADB_TARGET_RE`, `BSSID_RE`) validated before every command. |
| **Tampering / XSS** | Malicious SSID (e.g., `<script>alert(1)</script>`) or crafted Markdown injected into dashboard or `/docs` | Script execution in operator's browser | Zero `innerHTML` in `app.js` (pure `createElement` + `textContent`); `docs_renderer.py` HTML-escapes all content and blocks `javascript:` URLs. |
| **Information Disclosure** | Path traversal on `/vendor/../../...`, `/docs?page=../../etc/passwd`, or `/api/sessions/../../...` | Reading arbitrary host files over HTTP | `Path.relative_to()` containment in `server.py`, allowlisted `DOC_CATALOG` slugs in `docs_renderer.py`, and `SAFE_SESSION_NAME_RE` (`^[A-Za-z0-9_.-]+\.csv$`) in `storage/logger.py`. |
| **Information Disclosure** | Accidental commit of home BSSIDs, MAC addresses, or RSSI logs to Git | Privacy leak of home network layout | `.gitignore` strictly excludes `logs/`, `*.csv` (except synthetic `tests/fixtures/*.csv`), `*.meta.json`, `*.pcap*`, `dist/`, and `.env*`. |
| **Denial of Service** | Slow mobile browser stalls SSE stream or huge POST body exhausts memory | Frozen dashboard or OOM | Per-subscriber bounded `queue.Queue(maxsize=40)` dropping old frames; `_read_json_body()` caps POST payloads at `8192` bytes; `MultiApWatcher` caps watchlist at 8 BSSIDs; bounded `deque`s everywhere. |
| **Elevation of Privilege** | Leaving Wi-Fi NIC stuck in monitor mode after `sudo ./sniff monitor` | Loss of host internet connectivity | `MonitorInterfaceGuard` context manager + `SIGINT`/`SIGTERM` handlers restore managed mode automatically; documented manual recovery runbook. |
| **SSRF (Webhook)** | Non-HTTP scheme or malformed URL passed to `--webhook` | Unexpected protocol handling | `validate_webhook_url()` enforces `http://` or `https://` scheme + non-empty hostname and 3-second request timeout. |
