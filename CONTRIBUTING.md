# Contributing to Sniff Sniff

Thank you for helping make **Sniff Sniff** a sharper, more reliable local-first Wi-Fi vision system!

## Quick Start for Contributors

Sniff Sniff requires **Python 3.12+** and has **zero runtime third-party dependencies**.

```bash
# 1. Verify your environment
./sniff doctor

# 2. Run the full automated test suite (unittest, zero pip installs)
./sniff test

# 3. Optional: install dev linters/typecheckers in a virtual environment
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/ruff check src tests
.venv/bin/mypy src
.venv/bin/pytest -q
```

## Core Engineering Standards

1. **Zero runtime dependencies:** `pyproject.toml` keeps `dependencies = []`. All production code under `src/sniff_sniff/` must rely strictly on the Python 3.12 standard library.
2. **100% offline frontend:** All web UI assets under `src/sniff_sniff/web/static/` are vendored locally (no external CDNs). Never use `innerHTML` in `app.js`—construct DOM nodes with `document.createElement` and `textContent`.
3. **Subprocess safety:** Never call `subprocess` with `shell=True`. Validate all user-supplied interface names, BSSIDs, ADB targets, and webhook URLs with the helpers in `config.py`, `ap_watcher.py`, and `alerts.py`.
4. **Tooltip hygiene:** Patch live DOM elements in place during 0.3s SSE ticks; whenever rebuilding a dynamic container, call `disposeTooltips(container)` before clearing its children.
5. **Dual-audience docs:** Keep operator quickstart steps in `README.md` and deep engineering/API/architecture details in `docs/`.

## Commit & Pull Request Guidelines

- Use **Conventional Commits** (`feat(dsp): ...`, `fix(ui): ...`, `docs(portal): ...`, `test(...): ...`).
- Keep commits atomic and scoped to one logical change.
- Before opening a PR (targeting `dev` or `main`), verify:
  - `./sniff test` passes with zero failures.
  - `./sniff build-pyz` builds a working standalone zipapp (`python3 dist/sniff-sniff.pyz --version`).
  - No private logs (`logs/*.csv`), build outputs (`dist/`), or secrets (`.env`) are staged.
  - Relevant pages in `docs/` and `CHANGELOG.md` are updated.

See [docs/engineering/making-changes.md](docs/engineering/making-changes.md) for step-by-step recipes (such as adding a new `BaseSensor` plugin) and our full Definition of Done checklist.
