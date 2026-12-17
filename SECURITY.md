# Security Policy

## Supported Versions

| Version | Supported |
|---|---|
| `0.5.x` | ✅ Actively supported |
| `0.4.x` | ⚠️ Security fixes via upgrade to `0.5.x` |
| `< 0.4.0` | ❌ Unsupported |

## Trust Boundary & Deployment Model

Sniff Sniff is designed as a **personal, single-user, local-first home-network utility**:

- **No authentication or multi-tenancy:** Any client able to reach the HTTP port (`8765`) can read live RSSI telemetry, trigger nearby AP scans, drop markers, tune thresholds, or download recorded CSV sessions.
- **Loopback by default:** Standalone laptop mode (`./sniff laptop`) binds `127.0.0.1:8765`. Binding to `0.0.0.0` (`./sniff`, `--lan`, `hybrid`, `phone`) is explicit and should **only** be used on trusted home LANs with a subnet-scoped firewall rule:
  ```bash
  sudo ufw allow from <YOUR_SUBNET> to any port 8765 proto tcp
  ```
- **Never expose port `8765` directly to the public internet** without placing it behind a TLS + authenticating reverse proxy (or accessing remotely over an SSH tunnel: `ssh -N -L 8765:127.0.0.1:8765 user@host`).
- **Wireless ADB (`TCP:5555`):** Keep Android Wireless Debugging / `adb tcpip 5555` enabled only on your private home network, and disable it when connecting to public or untrusted Wi-Fi.
- **Passive Monitor Mode (`sudo ./sniff monitor`):** Requires root strictly for raw `AF_PACKET` socket capture and interface mode switching. `MonitorInterfaceGuard` restores managed mode on exit, `SIGINT`, and `SIGTERM`.

## Security Controls in Code

- Zero `shell=True` subprocess executions; strict regex allowlists for wireless interfaces, BSSIDs, ADB serials, and `http(s)` webhook URLs.
- Strict path-containment guards (`Path.relative_to` + filename allowlists) on `/vendor/`, `/docs`, and `/api/sessions/`.
- HTML-escaped Markdown rendering in `docs_renderer.py` (blocks `<script>` and `javascript:` links) and zero `innerHTML` usage in `app.js`.

For the full STRIDE threat analysis, see [docs/architecture/threat-model.md](docs/architecture/threat-model.md).

## Reporting a Vulnerability

If you discover a security vulnerability (command injection, path traversal, XSS in `/docs`, or unsafe privilege handling in `monitor` mode), please **do not** open a public issue with an active exploit. Instead, contact the repository maintainer privately via GitHub Security Advisories with steps to reproduce, and we will prioritize a fix and credit you in `CHANGELOG.md`.
