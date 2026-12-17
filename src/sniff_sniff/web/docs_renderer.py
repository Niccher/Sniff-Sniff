"""Zero-dependency Markdown-to-Bootstrap-HTML renderer for the in-app `/docs` hub."""

from __future__ import annotations

import html
import importlib.resources
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sniff_sniff.versioning import REPO_ROOT

INLINE_CODE_RE = re.compile(r"`([^`]+)`")
BOLD_RE = re.compile(r"\*\*([^*]+)\*\*")
ITALIC_RE = re.compile(r"(?<!\*)\*([^*]+)\*(?!\*)")
LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
ORDERED_ITEM_RE = re.compile(r"^\d+\.\s+(.*)$")


@dataclass(frozen=True)
class DocPage:
    """Allowlisted documentation page backed by a real repository Markdown file."""

    slug: str
    title: str
    icon: str
    rel_path: str


DOC_CATALOG: tuple[DocPage, ...] = (
    DocPage("quickstart", "Quickstart & Overview", "bi-rocket-takeoff", "README.md"),
    DocPage("architecture", "Architecture & API", "bi-diagram-3", "docs/architecture.md"),
    DocPage("troubleshooting", "Troubleshooting & Tuning", "bi-wrench-adjustable", "docs/troubleshooting.md"),
    DocPage("esp32", "ESP32-S3 CSI Plugin", "bi-cpu", "docs/esp32_csi.md"),
    DocPage("changelog", "Changelog", "bi-clock-history", "CHANGELOG.md"),
)


def _format_inline(raw: str) -> str:
    """Safely escape text and convert inline Markdown (`code`, **bold**, *italic*, links)."""
    escaped = html.escape(raw, quote=True)

    # Protect inline code spans from further emphasis replacement
    code_tokens: list[str] = []

    def _stash_code(match: re.Match[str]) -> str:
        idx = len(code_tokens)
        code_tokens.append(f'<code class="doc-inline-code">{match.group(1)}</code>')
        return f"@@CODE{idx}@@"

    text = INLINE_CODE_RE.sub(_stash_code, escaped)

    def _safe_link(match: re.Match[str]) -> str:
        label, href = match.group(1), match.group(2).strip()
        # Map internal docs links cleanly to /docs?page=<slug>
        internal_map = {
            "docs/architecture.md": "/docs?page=architecture",
            "docs/troubleshooting.md": "/docs?page=troubleshooting",
            "README.md": "/docs?page=quickstart",
            "CHANGELOG.md": "/docs?page=changelog",
        }
        if href in internal_map:
            return f'<a href="{internal_map[href]}" class="link-info">{label}</a>'
        if href.startswith(("http://", "https://", "/")):
            target = ' target="_blank" rel="noopener noreferrer"' if href.startswith("http") else ""
            return f'<a href="{href}" class="link-info"{target}>{label}</a>'
        return label

    text = LINK_RE.sub(_safe_link, text)
    text = BOLD_RE.sub(r"<strong>\1</strong>", text)
    text = ITALIC_RE.sub(r"<em>\1</em>", text)

    for idx, snippet in enumerate(code_tokens):
        text = text.replace(f"@@CODE{idx}@@", snippet)
    return text


def _is_table_separator(line: str) -> bool:
    stripped = line.strip().strip("|")
    if not stripped:
        return False
    return all(re.match(r"^:?-{2,}:?$", cell.strip()) for cell in stripped.split("|"))


UNESCAPED_PIPE_RE = re.compile(r"(?<!\\)\|")


def _split_table_row(line: str) -> list[str]:
    """Split a GFM table row on unescaped `|` delimiters and unescape `\\|` inside cells."""
    trimmed = line.strip()
    if trimmed.startswith("|"):
        trimmed = trimmed[1:]
    if trimmed.endswith("|") and not trimmed.endswith(r"\|"):
        trimmed = trimmed[:-1]
    return [cell.strip().replace(r"\|", "|") for cell in UNESCAPED_PIPE_RE.split(trimmed)]


def render_markdown_to_html(markdown_text: str) -> str:
    """Convert standard GFM Markdown into clean, sanitized Bootstrap 5 HTML."""
    lines = markdown_text.splitlines()
    out: list[str] = []
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # Fenced code block
        if stripped.startswith("```"):
            lang = html.escape(stripped[3:].strip())
            code_lines: list[str] = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                code_lines.append(html.escape(lines[i]))
                i += 1
            i += 1
            cls = f' class="language-{lang}"' if lang else ""
            out.append(
                f'<pre class="doc-pre rounded p-3 border border-secondary-subtle"><code{cls}>'
                + "\n".join(code_lines)
                + "</code></pre>"
            )
            continue

        # Headings (# .. ####)
        heading_m = re.match(r"^(#{1,4})\s+(.*)$", stripped)
        if heading_m:
            level = len(heading_m.group(1))
            text = _format_inline(heading_m.group(2))
            slug = re.sub(r"[^a-z0-9]+", "-", heading_m.group(2).lower()).strip("-")
            cls = "mt-4 mb-2 pb-1 border-bottom border-secondary-subtle" if level <= 2 else "mt-3 mb-2"
            out.append(f'<h{level} id="{slug}" class="{cls}">{text}</h{level}>')
            i += 1
            continue

        # Horizontal rule
        if re.match(r"^[-*_]{3,}$", stripped):
            out.append('<hr class="border-secondary-subtle my-4" />')
            i += 1
            continue

        # GFM table
        if "|" in stripped and (i + 1) < n and _is_table_separator(lines[i + 1]):
            headers = _split_table_row(stripped)
            i += 2
            rows: list[list[str]] = []
            while i < n and "|" in lines[i].strip() and lines[i].strip():
                rows.append(_split_table_row(lines[i]))
                i += 1
            th_html = "".join(f"<th>{_format_inline(h)}</th>" for h in headers)
            col_count = len(headers)
            body_html = ""
            for r in rows:
                padded = r[:col_count] + [""] * max(0, col_count - len(r))
                tds = "".join(f"<td>{_format_inline(c)}</td>" for c in padded)
                body_html += f"<tr>{tds}</tr>"
            out.append(
                '<div class="table-responsive my-3">'
                '<table class="table table-sm table-striped align-middle">'
                f'<thead class="table-dark"><tr>{th_html}</tr></thead>'
                f"<tbody>{body_html}</tbody>"
                "</table></div>"
            )
            continue

        # Unordered list
        if stripped.startswith(("* ", "- ")):
            items: list[str] = []
            while i < n and lines[i].strip().startswith(("* ", "- ")):
                items.append(f"<li>{_format_inline(lines[i].strip()[2:])}</li>")
                i += 1
            out.append('<ul class="mb-3">' + "".join(items) + "</ul>")
            continue

        # Ordered list
        if ORDERED_ITEM_RE.match(stripped):
            items = []
            while i < n:
                om = ORDERED_ITEM_RE.match(lines[i].strip())
                if not om:
                    break
                items.append(f"<li>{_format_inline(om.group(1))}</li>")
                i += 1
            out.append('<ol class="mb-3">' + "".join(items) + "</ol>")
            continue

        # Blockquote
        if stripped.startswith("> "):
            bq_lines: list[str] = []
            while i < n and lines[i].strip().startswith("> "):
                bq_lines.append(_format_inline(lines[i].strip()[2:]))
                i += 1
            out.append(
                '<blockquote class="blockquote small border-start border-info border-3 ps-3 text-secondary my-3">'
                + "<br/>".join(bq_lines)
                + "</blockquote>"
            )
            continue

        # Paragraph
        para_lines: list[str] = []
        while i < n and lines[i].strip() and not lines[i].strip().startswith(("#", "```", "* ", "- ", "> ")):
            if ORDERED_ITEM_RE.match(lines[i].strip()):
                break
            para_lines.append(_format_inline(lines[i].strip()))
            i += 1
        out.append(f'<p class="mb-3">{" ".join(para_lines)}</p>')

    return "\n".join(out)


def load_doc_page(slug: str, *, repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Load and render one allowlisted documentation page (supports both repo and `.pyz` zipapp)."""
    page = next((p for p in DOC_CATALOG if p.slug == slug), DOC_CATALOG[0])
    target = repo_root / page.rel_path
    raw_md: str | None = None
    if target.is_file():
        raw_md = target.read_text(encoding="utf-8")
    else:
        try:
            bundled = importlib.resources.files("sniff_sniff.web").joinpath(
                "bundled_docs", Path(page.rel_path).name
            )
            if bundled.is_file():
                raw_md = bundled.read_text(encoding="utf-8")
        except Exception:
            raw_md = None

    if raw_md is not None:
        rendered = render_markdown_to_html(raw_md)
    else:
        rendered = f'<div class="alert alert-warning">Documentation file <code>{html.escape(page.rel_path)}</code> was not found.</div>'

    return {
        "slug": page.slug,
        "title": page.title,
        "icon": page.icon,
        "source_file": page.rel_path,
        "html": rendered,
        "pages": [
            {"slug": p.slug, "title": p.title, "icon": p.icon, "source_file": p.rel_path}
            for p in DOC_CATALOG
        ],
    }
