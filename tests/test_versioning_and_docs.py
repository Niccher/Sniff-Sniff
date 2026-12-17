"""Unit tests for build versioning, Git metadata, and zero-dependency Markdown `/docs` renderer."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sniff_sniff.versioning import API_VERSION, APP_VERSION, get_build_info
from sniff_sniff.web.docs_renderer import DOC_CATALOG, load_doc_page, render_markdown_to_html


class TestVersioningAndDocs(unittest.TestCase):
    def test_build_info_metadata(self) -> None:
        info = get_build_info()
        self.assertEqual(info.version, APP_VERSION)
        self.assertEqual(info.api_version, API_VERSION)
        self.assertTrue(len(info.commit_hash) >= 3)
        self.assertTrue(len(info.commit_date) >= 4)
        self.assertIn(APP_VERSION, info.asset_version)

    def test_markdown_renderer_features_and_xss_sanitization(self) -> None:
        md = """# Main Title

A paragraph with **bold**, *italic*, `inline_code`, and [Arch](docs/architecture.md).

> A helpful callout

| Mode | Result |
| :--- | :--- |
| laptop | OK |

```bash
./sniff doctor
```

<script>alert("xss")</script> [bad](javascript:alert(1))
"""
        rendered = render_markdown_to_html(md)
        self.assertIn('<h1 id="main-title"', rendered)
        self.assertIn("<strong>bold</strong>", rendered)
        self.assertIn("<em>italic</em>", rendered)
        self.assertIn('<code class="doc-inline-code">inline_code</code>', rendered)
        self.assertIn('/docs?page=architecture', rendered)
        self.assertIn("<table", rendered)
        self.assertIn("./sniff doctor", rendered)
        # XSS payloads must be escaped/neutralized
        self.assertNotIn("<script>", rendered)
        self.assertNotIn("javascript:alert", rendered)
        self.assertIn("&lt;script&gt;", rendered)

    def test_markdown_table_escaped_pipes_and_row_padding(self) -> None:
        md = """| Endpoint | Method | Purpose |
| :--- | :--- | :--- |
| `/api/network?sweep=0\\|1` | `GET` | Local NIC telemetry and LAN hosts |
| `/api/watchlist` | `GET \\| POST` | Toggle watched APs (`add\\|remove\\|clear`) |
"""
        rendered = render_markdown_to_html(md)
        self.assertIn("/api/network?sweep=0|1", rendered)
        self.assertIn("GET | POST", rendered)
        self.assertIn("add|remove|clear", rendered)
        self.assertNotIn("\\|", rendered)
        # Ensure each row still has exactly 3 cells (no broken 4-column split)
        self.assertEqual(rendered.count("<td>"), 6)

    def test_offline_shields_badges_and_github_alerts(self) -> None:
        md = """[![Release](https://img.shields.io/badge/Release-v0.5.0-blue.svg?logo=github)](https://github.com/Niccher/Sniff-Sniff/releases)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

> [!NOTE]
> Offline alert card works in `/docs`.
"""
        rendered = render_markdown_to_html(md, current_rel_path="README.md")
        self.assertNotIn("img.shields.io", rendered)
        self.assertIn("badge rounded-pill text-bg-primary", rendered)
        self.assertIn("badge rounded-pill text-bg-success", rendered)
        self.assertIn('href="/docs?page=license"', rendered)
        self.assertIn("alert alert-info", rendered)
        self.assertIn("Offline alert card works", rendered)

        # Verify offline visual architecture & sequence diagram rendering
        qs = load_doc_page("quickstart")
        self.assertIn("doc-diagram-card", qs["html"])
        self.assertIn("doc-diag-group", qs["html"])
        comm = load_doc_page("communication")
        self.assertIn("doc-seq-row", comm["html"])

    def test_load_all_allowlisted_docs_and_fallback_unknown_slug(self) -> None:
        slugs = {p.slug for p in DOC_CATALOG}
        self.assertIn("esp32", slugs)
        self.assertIn("license", slugs)
        self.assertIn("code-of-conduct", slugs)
        self.assertGreaterEqual(len(DOC_CATALOG), 31)
        for page in DOC_CATALOG:
            loaded = load_doc_page(page.slug)
            self.assertEqual(loaded["slug"], page.slug)
            self.assertGreater(len(loaded["html"]), 50)
            self.assertNotIn("was not found", loaded["html"], f"Missing doc for slug {page.slug}")
            # Ensure README quickstart table doesn't leak raw backslash-pipes
            if page.slug == "quickstart":
                self.assertNotIn("sweep=0\\", loaded["html"])
                self.assertIn('href="/docs?page=hub"', loaded["html"])
                self.assertIn('href="/docs?page=contributing"', loaded["html"])
                self.assertIn('href="/docs?page=license"', loaded["html"])
                self.assertIsNotNone(loaded["next_page"])
            if page.slug == "hub":
                self.assertIn('href="/docs?page=adr-0001"', loaded["html"])
                self.assertIn('href="/api/openapi.yaml"', loaded["html"])

        fallback = load_doc_page("../../etc/passwd")
        self.assertEqual(fallback["slug"], "quickstart")

    def test_markdown_internal_links_and_mkdocs_nav_integrity(self) -> None:
        import re

        from sniff_sniff.versioning import REPO_ROOT
        from sniff_sniff.web.docs_renderer import load_openapi_spec

        # Verify OpenAPI 3.0.3 spec loads cleanly
        spec = load_openapi_spec()
        self.assertIsNotNone(spec)
        assert spec is not None
        self.assertIn("openapi: 3.0.3", spec)

        # Verify every nav target in mkdocs.yml exists under docs/
        mkdocs_file = REPO_ROOT / "mkdocs.yml"
        self.assertTrue(mkdocs_file.is_file())
        mkdocs_text = mkdocs_file.read_text(encoding="utf-8")
        nav_paths = re.findall(r":\s+([A-Za-z0-9_./-]+\.md)\s*$", mkdocs_text, flags=re.MULTILINE)
        self.assertGreaterEqual(len(nav_paths), 20)
        for rel in nav_paths:
            self.assertTrue((REPO_ROOT / "docs" / rel).is_file(), f"Missing mkdocs nav target: docs/{rel}")

        # Verify every relative Markdown link across README.md and docs/**/*.md resolves on disk
        link_re = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
        md_files = [REPO_ROOT / "README.md", *(REPO_ROOT / "docs").rglob("*.md")]
        for md_path in md_files:
            content = md_path.read_text(encoding="utf-8")
            for raw_href in link_re.findall(content):
                href = raw_href.split("#", 1)[0].strip()
                if not href or href.startswith(("http://", "https://", "mailto:", "/")):
                    continue
                resolved = (md_path.parent / href).resolve()
                self.assertTrue(
                    resolved.exists(),
                    f"Broken relative link `{raw_href}` in {md_path.relative_to(REPO_ROOT)}",
                )


if __name__ == "__main__":
    unittest.main()
