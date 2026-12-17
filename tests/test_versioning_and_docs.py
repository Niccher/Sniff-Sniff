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

    def test_load_all_allowlisted_docs_and_fallback_unknown_slug(self) -> None:
        for page in DOC_CATALOG:
            loaded = load_doc_page(page.slug)
            self.assertEqual(loaded["slug"], page.slug)
            self.assertGreater(len(loaded["html"]), 50)

        fallback = load_doc_page("../../etc/passwd")
        self.assertEqual(fallback["slug"], "quickstart")


if __name__ == "__main__":
    unittest.main()
