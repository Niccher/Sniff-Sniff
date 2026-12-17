"""Zero-dependency Markdown-to-Bootstrap-HTML renderer for the in-app `/docs` hub."""

from __future__ import annotations

import html
import importlib.resources
import posixpath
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
UNESCAPED_PIPE_RE = re.compile(r"(?<!\\)\|")


@dataclass(frozen=True)
class DocPage:
    """Allowlisted documentation page backed by a real repository Markdown or text file."""

    slug: str
    title: str
    icon: str
    rel_path: str
    section: str


DOC_CATALOG: tuple[DocPage, ...] = (
    # Start Here
    DocPage("quickstart", "Quickstart & Overview", "bi-rocket-takeoff", "README.md", "Start Here"),
    DocPage("hub", "Engineering Hub", "bi-compass", "docs/README.md", "Start Here"),
    # Operator Guide
    DocPage("setup", "Setup & Run", "bi-play-circle", "docs/user/setup-and-run.md", "Operator Guide"),
    DocPage("configuration", "Configuration", "bi-sliders", "docs/user/configuration.md", "Operator Guide"),
    DocPage(
        "sensitivity",
        "Sensitivity & Room Setup",
        "bi-speedometer2",
        "docs/user/sensitivity-and-room-setup.md",
        "Operator Guide",
    ),
    DocPage(
        "troubleshooting",
        "Troubleshooting",
        "bi-wrench-adjustable",
        "docs/user/troubleshooting.md",
        "Operator Guide",
    ),
    # Architecture
    DocPage("architecture", "Architecture Overview", "bi-diagram-3", "docs/architecture/overview.md", "Architecture"),
    DocPage(
        "communication",
        "Communication & SSE",
        "bi-broadcast",
        "docs/architecture/communication.md",
        "Architecture",
    ),
    DocPage(
        "data-and-storage",
        "Data & Storage",
        "bi-database",
        "docs/architecture/data-and-storage.md",
        "Architecture",
    ),
    DocPage(
        "deployment",
        "Deployment & Packaging",
        "bi-box-seam",
        "docs/architecture/deployment.md",
        "Architecture",
    ),
    DocPage(
        "threat-model",
        "Threat Model (STRIDE)",
        "bi-shield-check",
        "docs/architecture/threat-model.md",
        "Architecture",
    ),
    # API Specifications
    DocPage("api", "REST & SSE Contract", "bi-braces", "docs/api/contract.md", "API Specifications"),
    # Sensor Handbooks
    DocPage("sensor-laptop", "Laptop Wi-Fi", "bi-laptop", "docs/sensors/laptop-wifi.md", "Sensor Handbooks"),
    DocPage("sensor-android", "Android Phone (ADB)", "bi-phone", "docs/sensors/android-adb.md", "Sensor Handbooks"),
    DocPage("esp32", "ESP32-S3 CSI Plugin", "bi-cpu", "docs/sensors/esp32-csi.md", "Sensor Handbooks"),
    DocPage(
        "sensor-monitor",
        "Passive 10 Hz Monitor",
        "bi-radar",
        "docs/sensors/passive-monitor.md",
        "Sensor Handbooks",
    ),
    # Engineering & Quality
    DocPage(
        "local-dev",
        "Local Development",
        "bi-terminal",
        "docs/engineering/local-development.md",
        "Engineering & Quality",
    ),
    DocPage(
        "making-changes",
        "Making Changes",
        "bi-code-slash",
        "docs/engineering/making-changes.md",
        "Engineering & Quality",
    ),
    DocPage(
        "dsp-math",
        "DSP & Presence Math",
        "bi-graph-up",
        "docs/engineering/dsp-and-presence.md",
        "Engineering & Quality",
    ),
    DocPage("testing", "Testing Guide", "bi-check2-circle", "docs/engineering/testing.md", "Engineering & Quality"),
    DocPage("release", "Release & Versioning", "bi-tag", "docs/engineering/release.md", "Engineering & Quality"),
    # Operational Runbooks
    DocPage(
        "runbook-service",
        "Service & Wi-Fi Recovery",
        "bi-life-preserver",
        "docs/runbooks/service-operations.md",
        "Operational Runbooks",
    ),
    DocPage(
        "runbook-backup",
        "Data Backup & Export",
        "bi-archive",
        "docs/runbooks/data-backup-and-export.md",
        "Operational Runbooks",
    ),
    # Architecture Decision Records
    DocPage(
        "adr-0001",
        "ADR 0001: Stdlib & Vendored UI",
        "bi-journal-text",
        "docs/adr/0001-zero-dependency-stdlib-and-vendored-ui.md",
        "Architecture Decisions",
    ),
    DocPage(
        "adr-0002",
        "ADR 0002: Adaptive DSP & Hold",
        "bi-journal-text",
        "docs/adr/0002-adaptive-median-dsp-and-occupancy-hold.md",
        "Architecture Decisions",
    ),
    DocPage(
        "adr-0003",
        "ADR 0003: Persistent ADB & LAN",
        "bi-journal-text",
        "docs/adr/0003-persistent-adb-shell-and-lan-auto-discovery.md",
        "Architecture Decisions",
    ),
    DocPage(
        "adr-0004",
        "ADR 0004: Offline Docs & Zipapp",
        "bi-journal-text",
        "docs/adr/0004-offline-markdown-docs-hub-and-zipapp-packaging.md",
        "Architecture Decisions",
    ),
    # Project & Governance
    DocPage("changelog", "Changelog", "bi-clock-history", "CHANGELOG.md", "Project & Governance"),
    DocPage("contributing", "Contributing", "bi-people", "CONTRIBUTING.md", "Project & Governance"),
    DocPage("security", "Security Policy", "bi-shield-lock", "SECURITY.md", "Project & Governance"),
    DocPage("code-of-conduct", "Code of Conduct", "bi-heart", "CODE_OF_CONDUCT.md", "Project & Governance"),
    DocPage("license", "MIT License", "bi-file-earmark-text", "LICENSE", "Project & Governance"),
)

_LEGACY_PATH_ALIASES: dict[str, str] = {
    "docs/architecture.md": "/docs?page=architecture",
    "docs/troubleshooting.md": "/docs?page=troubleshooting",
    "docs/esp32_csi.md": "/docs?page=esp32",
    "docs/api/openapi.yaml": "/api/openapi.yaml",
    "api/openapi.yaml": "/api/openapi.yaml",
    "openapi.yaml": "/api/openapi.yaml",
}


def _build_rel_path_index() -> dict[str, str]:
    mapping = {posixpath.normpath(p.rel_path): f"/docs?page={p.slug}" for p in DOC_CATALOG}
    mapping.update(_LEGACY_PATH_ALIASES)
    return mapping


def _resolve_internal_href(href: str, current_rel_path: str) -> str | None:
    """Resolve a repository-relative link from `current_rel_path` into a `/docs?page=...` URL."""
    base_href, _, fragment = href.partition("#")
    base_href = base_href.strip()
    if not base_href:
        return f"#{fragment}" if fragment else None

    index = _build_rel_path_index()
    # Direct lookup first (handles links written from repo root)
    norm_direct = posixpath.normpath(base_href)
    if norm_direct in index:
        target = index[norm_direct]
        return f"{target}#{fragment}" if fragment else target

    # Relative lookup against current document's directory
    parent_dir = posixpath.dirname(current_rel_path)
    resolved = posixpath.normpath(posixpath.join(parent_dir, base_href))
    if resolved in index:
        target = index[resolved]
        return f"{target}#{fragment}" if fragment else target
    return None


def _format_inline(raw: str, *, current_rel_path: str = "README.md") -> str:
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
        if href.lower().startswith(("javascript:", "data:", "vbscript:")):
            return label
        internal_url = _resolve_internal_href(href, current_rel_path)
        if internal_url is not None:
            return f'<a href="{internal_url}" class="link-info">{label}</a>'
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


def _split_table_row(line: str) -> list[str]:
    """Split a GFM table row on unescaped `|` delimiters and unescape `\\|` inside cells."""
    trimmed = line.strip()
    if trimmed.startswith("|"):
        trimmed = trimmed[1:]
    if trimmed.endswith("|") and not trimmed.endswith(r"\|"):
        trimmed = trimmed[:-1]
    return [cell.strip().replace(r"\|", "|") for cell in UNESCAPED_PIPE_RE.split(trimmed)]


def render_markdown_to_html(markdown_text: str, *, current_rel_path: str = "README.md") -> str:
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
            text = _format_inline(heading_m.group(2), current_rel_path=current_rel_path)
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
            th_html = "".join(
                f"<th>{_format_inline(h, current_rel_path=current_rel_path)}</th>" for h in headers
            )
            col_count = len(headers)
            body_html = ""
            for r in rows:
                padded = r[:col_count] + [""] * max(0, col_count - len(r))
                tds = "".join(
                    f"<td>{_format_inline(c, current_rel_path=current_rel_path)}</td>" for c in padded
                )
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
                items.append(
                    f"<li>{_format_inline(lines[i].strip()[2:], current_rel_path=current_rel_path)}</li>"
                )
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
                items.append(
                    f"<li>{_format_inline(om.group(1), current_rel_path=current_rel_path)}</li>"
                )
                i += 1
            out.append('<ol class="mb-3">' + "".join(items) + "</ol>")
            continue

        # Blockquote
        if stripped.startswith("> "):
            bq_lines: list[str] = []
            while i < n and lines[i].strip().startswith("> "):
                bq_lines.append(
                    _format_inline(lines[i].strip()[2:], current_rel_path=current_rel_path)
                )
                i += 1
            out.append(
                '<blockquote class="blockquote small border-start border-info border-3 ps-3 text-secondary my-3">'
                + "<br/>".join(bq_lines)
                + "</blockquote>"
            )
            continue

        # Paragraph
        para_lines: list[str] = []
        while (
            i < n
            and lines[i].strip()
            and not lines[i].strip().startswith(("#", "```", "* ", "- ", "> "))
        ):
            if ORDERED_ITEM_RE.match(lines[i].strip()):
                break
            para_lines.append(_format_inline(lines[i].strip(), current_rel_path=current_rel_path))
            i += 1
        out.append(f'<p class="mb-3">{" ".join(para_lines)}</p>')

    return "\n".join(out)


def _read_repo_or_bundled(rel_path: str, *, repo_root: Path = REPO_ROOT) -> str | None:
    """Read a documentation or spec file from repo checkout or `.pyz` bundled_docs."""
    target = repo_root / rel_path
    if target.is_file():
        return target.read_text(encoding="utf-8")
    try:
        bundled = importlib.resources.files("sniff_sniff.web").joinpath(
            "bundled_docs", *Path(rel_path).parts
        )
        if bundled.is_file():
            return bundled.read_text(encoding="utf-8")
    except Exception:
        pass
    return None


def load_openapi_spec(*, repo_root: Path = REPO_ROOT) -> str | None:
    """Load the OpenAPI 3.0.3 YAML specification from repo or `.pyz` bundle."""
    return _read_repo_or_bundled("docs/api/openapi.yaml", repo_root=repo_root)


def load_doc_page(slug: str, *, repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Load and render one allowlisted documentation page (supports both repo and `.pyz` zipapp)."""
    page_idx = next((idx for idx, p in enumerate(DOC_CATALOG) if p.slug == slug), 0)
    page = DOC_CATALOG[page_idx]
    raw_text = _read_repo_or_bundled(page.rel_path, repo_root=repo_root)

    if raw_text is not None:
        if page.rel_path.lower().endswith(".md"):
            rendered = render_markdown_to_html(raw_text, current_rel_path=page.rel_path)
        else:
            rendered = (
                f'<h1 class="mt-2 mb-3 pb-1 border-bottom border-secondary-subtle">'
                f"{html.escape(page.title)}</h1>"
                f'<pre class="doc-pre rounded p-3 border border-secondary-subtle">'
                f"<code>{html.escape(raw_text)}</code></pre>"
            )
    else:
        rendered = (
            f'<div class="alert alert-warning">Documentation file '
            f"<code>{html.escape(page.rel_path)}</code> was not found.</div>"
        )

    prev_page = DOC_CATALOG[page_idx - 1] if page_idx > 0 else None
    next_page = DOC_CATALOG[page_idx + 1] if (page_idx + 1) < len(DOC_CATALOG) else None

    return {
        "slug": page.slug,
        "title": page.title,
        "icon": page.icon,
        "section": page.section,
        "source_file": page.rel_path,
        "html": rendered,
        "prev_page": {"slug": prev_page.slug, "title": prev_page.title} if prev_page else None,
        "next_page": {"slug": next_page.slug, "title": next_page.title} if next_page else None,
        "pages": [
            {
                "slug": p.slug,
                "title": p.title,
                "icon": p.icon,
                "section": p.section,
                "source_file": p.rel_path,
            }
            for p in DOC_CATALOG
        ],
    }
