# Deployment & Packaging Guide

Sniff Sniff ships with three zero-friction deployment mechanisms—all requiring only **Python 3.12+** and zero `pip install`.

---

## 1. Direct Repository Launcher (`./sniff`)

Best for active tinkering, `git pull` updates, and running tests:
```bash
./sniff run --lan --open
```
- **Automatic port fallback:** If `8765` is occupied, `create_web_server(..., auto_port_fallback=True)` probes `8765–8780` and binds the first free port.
- **Graceful standby mode:** If no Wi-Fi NIC or ADB phone is present at startup, `auto` mode still launches the web dashboard cleanly so you can hot-attach a phone or inspect saved CSV traces.

---

## 2. Single-File Portable Zipapp (`dist/sniff-sniff.pyz`)

Build a single self-contained executable archive (~320 KB) bundling the entire `sniff_sniff` package, vendored Bootstrap 5.3.3 + Bootstrap Icons, OpenAPI 3.0 spec, and Markdown docs:

```bash
./sniff build-pyz
# Copy dist/sniff-sniff.pyz to any Linux/Windows/macOS machine with Python 3.12+
python3 dist/sniff-sniff.pyz doctor
python3 dist/sniff-sniff.pyz run --lan --open
```

Inside the `.pyz`, `web/server.py` and `web/docs_renderer.py` load static assets and docs via stdlib `importlib.resources.files("sniff_sniff.web")` so no extraction step is required.

---

## 3. Rootless Linux Desktop Launcher & User `systemd` Service

Install an application-menu entry (using the custom `favicon.svg` icon) and/or a persistent user-level background daemon (no `sudo` required):

```bash
# 1. Dry-run preview
./sniff install-service --desktop --systemd --dry-run

# 2. Install & enable auto-start on login
./sniff install-service --desktop --systemd --mode auto --port 8765

# 3. Inspect or stop later
systemctl --user status sniff-sniff.service
journalctl --user -u sniff-sniff.service -f

# 4. Uninstall cleanly
./sniff uninstall-service
```

Generated locations:
- Desktop entry: `~/.local/share/applications/sniff-sniff.desktop`
- Systemd unit: `~/.config/systemd/user/sniff-sniff.service`

---

## 4. LAN Firewall & Remote SSH Tunneling

- **Trusted home LAN (UFW):**
  ```bash
  sudo ufw allow from <YOUR_SUBNET> to any port 8765 proto tcp
  ```
- **Remote access over SSH (never expose port `8765` publicly):**
  ```bash
  ssh -N -L 8765:127.0.0.1:8765 user@your-laptop
  ```
