# ADR 0003: Persistent ADB Shell & 3-Stage LAN Auto-Discovery

- **Status:** Accepted
- **Date:** 2026-12-17

## Context and Problem Statement
Using an Android phone as a second Wi-Fi RF receiver over ADB without writing or sideloading an Android APK requires polling `cmd wifi status` every ~300 ms and finding the phone's dynamic DHCP IP on the home LAN effortlessly.

## Decision Drivers
- Zero Android APK installation or phone rooting.
- Low CPU overhead and minimal polling jitter at ~3.3 Hz.
- Effortless discovery even when the phone's LAN IP changes, plus live hot-attach into a running dashboard.

## Considered Options
1. **Spawn `adb shell cmd wifi status` once per tick + manual IP flag** — high fork/exec overhead and tedious manual IP lookup.
2. **Single persistent `adb -s <target> shell` loop + 3-stage LAN discovery (online ADB → mDNS → 64-worker `/24` TCP:5555 probe) + live hot-attach** — low latency, self-healing reconnects, and zero-restart attachment.

## Decision Outcome
Adopted **Option 2** in `android_adb.py` and `adb_discover.py`, with `--no-adb-discover` provided as an explicit opt-out for office or public networks.

## Consequences
- **Positive:** Smooth dual-path Laptop + Phone sensing out-of-the-box; remote keepalive ping cleans up cleanly via shell `trap`.
- **Negative:** Android Wi-Fi HAL still caches RSSI intermittently when the screen sleeps (documented in `docs/user/troubleshooting.md`).
