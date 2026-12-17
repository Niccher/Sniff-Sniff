# ADR 0001: Zero-Dependency Python Stdlib Backend & Locally Vendored Web UI

- **Status:** Accepted
- **Date:** 2026-12-17

## Context and Problem Statement
Users want to clone or copy **Sniff Sniff** onto any Linux, Windows, or macOS laptop and start monitoring Wi-Fi motion immediately—even on an offline home LAN with no `pip`, no virtual environment, and no internet CDN access.

## Decision Drivers
- Zero-friction out-of-the-box execution (`./sniff` or `python3 dist/sniff-sniff.pyz`).
- Complete offline operation on isolated home LANs (zero external font/JS/CSS CDNs).
- Small attack surface and straightforward packaging into a single-file `.pyz` zipapp.

## Considered Options
1. **FastAPI + Uvicorn + npm/Vite frontend** — rich ecosystem, but requires virtualenv, `pip install`, and a JS build step.
2. **Python 3.12 stdlib (`ThreadingHTTPServer`, `statistics`, `struct`, `termios`) + locally vendored Bootstrap 5.3.3 / Bootstrap Icons + Vanilla ES6 `<canvas>`** — zero runtime installs, instant boot, single-file `.pyz` friendly.

## Decision Outcome
Adopted **Option 2**. All runtime Python code uses the Python 3.12 standard library (`dependencies = []` in `pyproject.toml`), and Bootstrap 5.3.3, Bootstrap Icons 1.11.3, and an offline pure-JS SVG QR encoder (`qr.js`) are vendored under `src/sniff_sniff/web/static/`.

## Consequences
- **Positive:** Clones and runs in under 1 second; packages into a ~320 KB `.pyz` executable; zero third-party supply-chain drift.
- **Negative:** Features like Markdown rendering, binary Radiotap parsing, and serial `termios` handling are maintained in-repo (mitigated via strict unit test coverage).
