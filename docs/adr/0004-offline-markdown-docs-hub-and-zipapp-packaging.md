# ADR 0004: Offline In-App Markdown Docs Hub, MkDocs Portal & Single-File Zipapp

- **Status:** Accepted
- **Date:** 2026-12-17

## Context and Problem Statement
Operators running Sniff Sniff on a local laptop or phone browser need offline access to quickstart, sensitivity calibration, and troubleshooting docs right inside `/docs`, while software engineers expect a standard dual-audience `docs/` tree, OpenAPI 3.0 spec, and Material for MkDocs portal matching sibling repositories.

## Decision Drivers
- Single source of truth: Git Markdown files under `README.md` and `docs/` must power both `/docs` and MkDocs without copy-paste drift.
- Docs and OpenAPI must continue working when packaged into a standalone `dist/sniff-sniff.pyz` zipapp.
- Zero runtime dependencies (no `markdown` or `pyyaml` pip installs at runtime).

## Considered Options
1. **Static hand-coded HTML help pages** — drifts immediately from `README.md` and `docs/`.
2. **Canonical Markdown tree in Git (`docs/`) + zero-dependency `docs_renderer.py` (`/docs`) + `mkdocs.yml` + `importlib.resources` bundling inside `.pyz`** — one canonical source powering both offline app help and MkDocs.

## Decision Outcome
Adopted **Option 2**. `installer.py` bundles `docs/` (including `docs/api/openapi.yaml`), `README.md`, `CHANGELOG.md`, `CONTRIBUTING.md`, and `SECURITY.md` into `sniff_sniff/web/bundled_docs/` inside `.pyz`, and automated tests verify link integrity and `mkdocs.yml` nav paths.

## Consequences
- **Positive:** Zero documentation drift across GitHub, MkDocs, offline `/docs`, and portable `.pyz` bundles.
- **Negative:** Complex Mermaid diagrams render as readable fenced code blocks in the offline zero-JS `/docs` viewer while rendering graphically on GitHub and Material for MkDocs.
