# Local Development Setup

Sniff Sniff is designed for instant native development with **Python 3.12+** and zero required build steps.

---

## 1. Native Quickstart (Zero Virtualenv Required)

```bash
git clone https://github.com/Niccher/Sniff-Sniff.git
cd "Sniff Sniff"

# Hardware check
./sniff doctor

# Run all unit, API, and docs link-integrity tests
./sniff test

# Launch dev server with verbose debug + HTTP access logs
./sniff run --lan -v --log-http
```

---

## 2. Optional Dev Tooling (`ruff`, `mypy`, `pytest`, `mkdocs`)

Create a local virtual environment (already gitignored) to run optional static analysis and `pytest` locally:

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"

# Lint & style check
.venv/bin/ruff check src tests

# Strict static type checking
.venv/bin/mypy src

# Pytest runner
.venv/bin/pytest -q
```

To preview the Material for MkDocs portal locally:
```bash
.venv/bin/pip install mkdocs-material
.venv/bin/mkdocs serve
```

---

## 3. Offline UI Development Without Live Hardware

Use the synthetic fixture CSV in `--web` replay mode so you can iterate on CSS, `<canvas>` charts, and the 2D Room Grid without needing a phone or live motion:

```bash
./sniff replay tests/fixtures/sample_session.csv --web --loop --speed 1.0
```
