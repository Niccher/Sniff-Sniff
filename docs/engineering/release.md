# Release & Versioning Process

Sniff Sniff follows [Semantic Versioning](https://semver.org/) and [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

---

## 1. Single Sources of Version Truth

| File | Field | Purpose |
|---|---|---|
| `src/sniff_sniff/versioning.py` | `APP_VERSION` & `API_VERSION` | Exposed in `--version`, `GET /api/status`, cache-busted asset query strings (`?v=...`), and the live web footer alongside live Git commit hash & date. |
| `pyproject.toml` | `version` | PEP 621 package version. |
| `docs/api/openapi.yaml` | `info.version` | OpenAPI 3.0.3 contract version. |
| `CHANGELOG.md` | `## [X.Y.Z] - YYYY-MM-DD` | Release history rendered inside `/docs?page=changelog`. |

---

## 2. Release Checklist

1. Bump `APP_VERSION`, `pyproject.toml`, and `docs/api/openapi.yaml` together.
2. Add a dated release section to `CHANGELOG.md`.
3. Run full test and link-integrity verification:
   ```bash
   ./sniff test
   ```
4. Build and verify the standalone portable zipapp:
   ```bash
   ./sniff build-pyz
   (cd /tmp && python3 "/path/to/dist/sniff-sniff.pyz" --version)
   ```
5. Run live hardware smoke tests (`./sniff doctor` and a short `./sniff cli --duration 3 --no-clear --no-log`).
6. Commit cleanly, verify `git status --short` is empty (`dist/` and `logs/` remain gitignored), and optionally create an annotated Git tag (`git tag -a v0.5.0 -m "Release v0.5.0"`).
