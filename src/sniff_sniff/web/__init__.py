"""Local HTTP + SSE dashboard server for desktop and mobile browsers."""

from __future__ import annotations

from sniff_sniff.web.server import create_web_server, serve_dashboard

__all__ = ["create_web_server", "serve_dashboard"]
