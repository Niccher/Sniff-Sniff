"""Zero-dependency local HTTP + SSE server for live desktop & mobile RF graphs."""

from __future__ import annotations

import html
import importlib.resources
import json
import mimetypes
import queue
import signal
import sys
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from sniff_sniff.logging_utils import (
    format_session_summary,
    get_logger,
    get_ring_buffer,
    should_use_color,
)
from sniff_sniff.runtime import MonitoringRuntime
from sniff_sniff.storage.logger import list_sessions, load_session_series, resolve_safe_session_path
from sniff_sniff.versioning import get_build_info
from sniff_sniff.web.docs_renderer import load_doc_page, load_openapi_spec

STATIC_DIR = Path(__file__).resolve().parent / "static"


def _read_static_bytes(rel_path: str) -> bytes | None:
    """Read a static asset safely from filesystem or inside a `.pyz` zipapp via importlib.resources."""
    clean = rel_path.lstrip("/")
    parts = [p for p in clean.split("/") if p]
    if not parts or any(p in (".", "..") or "\\" in p for p in parts):
        raise ValueError("Unsafe static asset path")

    # Prefer importlib.resources so both filesystem and compressed .pyz archives work seamlessly
    try:
        res = importlib.resources.files("sniff_sniff.web").joinpath("static", *parts)
        if res.is_file():
            return res.read_bytes()
    except Exception:
        pass

    root = STATIC_DIR.resolve()
    target = (root / Path(*parts)).resolve()
    try:
        target.relative_to(root)
    except ValueError as exc:
        raise ValueError("Path traversal blocked") from exc
    if target.is_file():
        return target.read_bytes()
    return None

EXTRA_MIME_TYPES: dict[str, str] = {
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".woff2": "font/woff2",
    ".woff": "font/woff",
    ".svg": "image/svg+xml",
}


class SniffHttpServer(ThreadingHTTPServer):
    """ThreadingHTTPServer carrying a reference to the MonitoringRuntime."""

    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, server_address: tuple[str, int], runtime: MonitoringRuntime) -> None:
        self.runtime = runtime
        super().__init__(server_address, DashboardRequestHandler)


class DashboardRequestHandler(BaseHTTPRequestHandler):
    """Handles static UI/vendor assets, `/docs`, JSON REST APIs, and live SSE streams."""

    server: SniffHttpServer

    def log_message(self, format: str, *args: object) -> None:
        if self.server.runtime.config.log_http:
            get_logger("http").info("%s - %s", self.address_string(), format % args)
        return

    def _send_bytes(self, body: bytes, content_type: str, status: int = HTTPStatus.OK) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, content: str, status: int = HTTPStatus.OK) -> None:
        body = content.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, payload: Any, status: int = HTTPStatus.OK) -> None:
        body = json.dumps(payload).encode("utf-8")
        build = get_build_info()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("X-Sniff-Version", build.version)
        self.send_header("X-Sniff-API-Version", build.api_version)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _render_template(self, template_name: str, replacements: dict[str, str]) -> str:
        raw_bytes = _read_static_bytes(template_name)
        if raw_bytes is None:
            raise FileNotFoundError(template_name)
        raw = raw_bytes.decode("utf-8")
        for key, value in replacements.items():
            raw = raw.replace(f"{{{{{key}}}}}", value)
        return raw

    def _serve_index(self) -> None:
        build = get_build_info()
        rendered = self._render_template(
            "index.html",
            {
                "ASSET_VERSION": build.asset_version,
                "APP_VERSION": html.escape(build.version),
                "API_VERSION": html.escape(build.api_version),
                "COMMIT_HASH": html.escape(build.commit_hash),
                "COMMIT_DATE": html.escape(build.commit_date),
            },
        )
        self._send_html(rendered)

    def _serve_docs_page(self, slug: str) -> None:
        build = get_build_info()
        doc = load_doc_page(slug)
        nav_items: list[str] = []
        current_section = ""
        for item in doc["pages"]:
            sec = item.get("section", "")
            if sec and sec != current_section:
                current_section = sec
                nav_items.append(
                    f'<div class="doc-nav-section text-uppercase text-secondary fw-semibold px-3 pt-3 pb-1" '
                    f'data-doc-section="{html.escape(sec)}">{html.escape(sec)}</div>'
                )
            is_active = item["slug"] == doc["slug"]
            item_cls = (
                "list-group-item list-group-item-action py-1 px-3 small active"
                if is_active
                else "list-group-item list-group-item-action bg-transparent py-1 px-3 small"
            )
            nav_items.append(
                f'<a href="/docs?page={html.escape(item["slug"])}" '
                f'data-doc-title="{html.escape(item["title"].lower())}" '
                f'class="{item_cls}">'
                f'<i class="bi {html.escape(item["icon"])} me-2"></i>'
                f'{html.escape(item["title"])}</a>'
            )

        prev_p = doc.get("prev_page")
        next_p = doc.get("next_page")
        prev_html = (
            f'<a href="/docs?page={html.escape(prev_p["slug"])}" class="btn btn-sm btn-outline-secondary">'
            f'<i class="bi bi-arrow-left me-1"></i>{html.escape(prev_p["title"])}</a>'
            if prev_p
            else "<span></span>"
        )
        next_html = (
            f'<a href="/docs?page={html.escape(next_p["slug"])}" class="btn btn-sm btn-outline-info">'
            f'{html.escape(next_p["title"])}<i class="bi bi-arrow-right ms-1"></i></a>'
            if next_p
            else "<span></span>"
        )
        prev_next_html = (
            f'<div class="d-flex flex-wrap justify-content-between align-items-center gap-2 '
            f'mt-4 pt-3 border-top border-secondary-subtle">{prev_html}{next_html}</div>'
        )

        rendered = self._render_template(
            "docs.html",
            {
                "ASSET_VERSION": build.asset_version,
                "APP_VERSION": html.escape(build.version),
                "API_VERSION": html.escape(build.api_version),
                "COMMIT_HASH": html.escape(build.commit_hash),
                "COMMIT_DATE": html.escape(build.commit_date),
                "DOC_TITLE": html.escape(doc["title"]),
                "DOC_SECTION": html.escape(doc.get("section", "Docs")),
                "DOC_SOURCE": html.escape(doc["source_file"]),
                "DOC_NAV_HTML": "\n".join(nav_items),
                "DOC_CONTENT_HTML": doc["html"],
                "DOC_PREV_NEXT_HTML": prev_next_html,
            },
        )
        self._send_html(rendered)

    def _send_static(self, rel_path: str) -> None:
        """Safely serve a file strictly contained inside static assets (works in `.pyz` too)."""
        try:
            data = _read_static_bytes(rel_path)
        except ValueError:
            self._send_json({"error": "Forbidden"}, HTTPStatus.FORBIDDEN)
            return
        if data is None:
            self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
            return

        suffix = Path(rel_path).suffix.lower()
        content_type = EXTRA_MIME_TYPES.get(suffix)
        if not content_type:
            guessed, _ = mimetypes.guess_type(Path(rel_path).name)
            content_type = guessed or "application/octet-stream"

        cache_header = "public, max-age=86400" if "/vendor/" in f"/{rel_path}" else "no-cache"
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache_header)
        self.end_headers()
        self.wfile.write(data)

    def _handle_sse(self) -> None:
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()

        sub_q = self.server.runtime.subscribe()
        try:
            init_data = json.dumps(self.server.runtime.get_status())
            self.wfile.write(f"event: init\ndata: {init_data}\n\n".encode("utf-8"))
            self.wfile.flush()

            while not self.server.runtime.stop_event.is_set():
                try:
                    msg = sub_q.get(timeout=10.0)
                    ev_name = str(msg.get("_event", "tick"))
                    ev_data = msg.get("data", msg)
                    chunk = f"event: {ev_name}\ndata: {json.dumps(ev_data)}\n\n".encode("utf-8")
                    self.wfile.write(chunk)
                    self.wfile.flush()
                except queue.Empty:
                    self.wfile.write(b": keepalive\n\n")
                    self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            self.server.runtime.unsubscribe(sub_q)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)

        if path in ("/", "/index.html"):
            self._serve_index()
            return
        if path in ("/docs", "/docs/"):
            slug = query.get("page", ["quickstart"])[0]
            self._serve_docs_page(slug)
            return
        if path in ("/favicon.svg", "/favicon.ico"):
            self._send_static("favicon.svg")
            return
        if path in ("/styles.css", "/app.js", "/qr.js") or path.startswith("/vendor/"):
            self._send_static(path.lstrip("/"))
            return
        if path == "/api/status":
            self._send_json(self.server.runtime.get_status())
            return
        if path == "/api/docs":
            slug = query.get("page", ["quickstart"])[0]
            self._send_json(load_doc_page(slug))
            return
        if path == "/api/openapi.yaml":
            spec = load_openapi_spec()
            if spec is None:
                self._send_json({"error": "OpenAPI spec not found"}, HTTPStatus.NOT_FOUND)
                return
            self._send_bytes(spec.encode("utf-8"), "application/yaml; charset=utf-8")
            return
        if path == "/api/events":
            self._handle_sse()
            return
        if path == "/api/network":
            sweep = query.get("sweep", ["0"])[0] in ("1", "true", "yes")
            self._send_json(self.server.runtime.refresh_network_inventory(active_sweep=sweep))
            return
        if path == "/api/scan":
            self._send_json({"aps": self.server.runtime.scan_nearby_aps()})
            return
        if path == "/api/watchlist":
            self._send_json({"watchlist": self.server.runtime.ap_watcher.list_items()})
            return
        if path == "/api/logs":
            lvl = query.get("level", ["ALL"])[0]
            try:
                limit = int(query.get("limit", ["120"])[0])
            except ValueError:
                limit = 120
            self._send_json({"logs": get_ring_buffer().get_entries(level=lvl, limit=limit)})
            return
        if path == "/api/sessions":
            sessions = [s.to_dict() for s in list_sessions(self.server.runtime.config.log_dir)]
            self._send_json({"sessions": sessions})
            return

        if path.startswith("/api/sessions/"):
            rest = path[len("/api/sessions/") :]
            if rest.endswith("/download"):
                fname = urllib.parse.unquote(rest[: -len("/download")])
                self._serve_csv_download(fname)
                return
            fname = urllib.parse.unquote(rest)
            self._serve_session_json(fname)
            return

        self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)

    def _serve_session_json(self, filename: str) -> None:
        try:
            data = load_session_series(self.server.runtime.config.log_dir, filename)
            self._send_json(data)
        except ValueError as exc:
            self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
        except FileNotFoundError:
            self._send_json({"error": "Session not found"}, HTTPStatus.NOT_FOUND)

    def _serve_csv_download(self, filename: str) -> None:
        try:
            target = resolve_safe_session_path(self.server.runtime.config.log_dir, filename)
            if not target.is_file():
                self._send_json({"error": "Session not found"}, HTTPStatus.NOT_FOUND)
                return
            raw = target.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Disposition", f'attachment; filename="{target.name}"')
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        except ValueError as exc:
            self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    def _read_json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length < 0 or length > 8192:
            raise ValueError("Invalid request body size")
        if length == 0:
            return {}
        parsed = json.loads(self.rfile.read(length).decode("utf-8"))
        if not isinstance(parsed, dict):
            raise ValueError("JSON body must be an object")
        return parsed

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path == "/api/recalibrate":
            self.server.runtime.recalibrate()
            self._send_json({"ok": True, "message": "Recalibration triggered"})
            return

        if path == "/api/adb/discover":
            result = self.server.runtime.discover_and_attach_phones(active_probe=True)
            self._send_json({"ok": True, **result})
            return

        if path == "/api/watchlist":
            try:
                body = self._read_json_body()
                action = str(body.get("action", "")).strip().lower()
                if action == "clear":
                    items = self.server.runtime.ap_watcher.clear()
                elif action == "add":
                    items = self.server.runtime.ap_watcher.add(
                        str(body.get("bssid", "")),
                        str(body.get("ssid", "")),
                    )
                elif action == "remove":
                    items = self.server.runtime.ap_watcher.remove(str(body.get("bssid", "")))
                else:
                    raise ValueError("action must be 'add', 'remove', or 'clear'")
                self._send_json({"ok": True, "watchlist": items})
            except (ValueError, TypeError, json.JSONDecodeError) as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/marker":
            try:
                body = self._read_json_body()
                note = str(body.get("note", "")).strip()[:120]
                marker = self.server.runtime.add_marker(note)
                self._send_json({"ok": True, "marker": marker})
            except (ValueError, TypeError, json.JSONDecodeError) as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/config":
            try:
                body = self._read_json_body()
                if not body:
                    raise ValueError("Empty configuration payload")
                delta_enter = body.get("delta_enter")
                std_enter = body.get("std_enter")
                occupancy_hold_s = body.get("occupancy_hold_s")
                if delta_enter is not None:
                    delta_enter = float(delta_enter)
                    if not (0.5 <= delta_enter <= 20.0):
                        raise ValueError("delta_enter must be between 0.5 and 20.0")
                if std_enter is not None:
                    std_enter = float(std_enter)
                    if not (0.2 <= std_enter <= 10.0):
                        raise ValueError("std_enter must be between 0.2 and 10.0")
                if occupancy_hold_s is not None:
                    occupancy_hold_s = float(occupancy_hold_s)
                    if not (15.0 <= occupancy_hold_s <= 3600.0):
                        raise ValueError("occupancy_hold_s must be between 15 and 3600 seconds")
                updated = self.server.runtime.update_thresholds(
                    delta_enter=delta_enter,
                    std_enter=std_enter,
                    occupancy_hold_s=occupancy_hold_s,
                )
                self._send_json(
                    {
                        "ok": True,
                        "thresholds": updated,
                        "occupancy_hold_s": self.server.runtime.fusion.occupancy_hold_s,
                    }
                )
            except (ValueError, TypeError, json.JSONDecodeError) as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return

        self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)


def create_web_server(
    runtime: MonitoringRuntime,
    host: str,
    port: int,
    *,
    auto_port_fallback: bool = False,
) -> SniffHttpServer:
    """Instantiate a configured SniffHttpServer, optionally probing next free ports if busy."""
    if not auto_port_fallback or port == 0:
        return SniffHttpServer((host, port), runtime)

    last_err: OSError | None = None
    for candidate in range(port, port + 16):
        try:
            return SniffHttpServer((host, candidate), runtime)
        except OSError as exc:
            last_err = exc
    assert last_err is not None
    raise last_err


def serve_dashboard(
    runtime: MonitoringRuntime,
    host: str,
    port: int,
    *,
    open_browser: bool = False,
) -> None:
    """Start the background sensor runtime and serve the live web dashboard until interrupted."""
    server = create_web_server(runtime, host, port, auto_port_fallback=True)
    actual_port = int(server.server_address[1])
    runtime.config.port = actual_port
    runtime.start_background_loop()
    build = get_build_info()
    verdict = runtime.network_card.verdict
    log = get_logger("server")

    log.info(
        "Sniff Sniff v%s (%s) started [%s mode]",
        build.version,
        build.commit_hash,
        runtime.effective_mode.upper(),
    )
    if actual_port != port:
        log.warning("Port %d was busy; automatically bound to %d", port, actual_port)
    if verdict:
        log.info("Chipset: [%s] %s", verdict.badge_text, verdict.headline)
    log.info("Local URL:  http://127.0.0.1:%d", actual_port)
    if host == "0.0.0.0" and runtime.lan_ip:
        log.info("Phone URL:  http://%s:%d", runtime.lan_ip, actual_port)
    elif host != "127.0.0.1":
        log.info("Bind URL:   http://%s:%d", host, actual_port)
    log.info("Docs URL:   http://127.0.0.1:%d/docs", actual_port)
    if runtime.logger.current_path:
        log.info("CSV Log:    %s", runtime.logger.current_path)
    for note in runtime.startup_notes:
        log.warning("%s", note)
    log.info("Press Ctrl+C to stop.")

    if open_browser:
        import webbrowser

        try:
            webbrowser.open(f"http://127.0.0.1:{actual_port}")
        except Exception:
            pass

    def _on_sigterm(_sig: int, _frame: object) -> None:
        raise KeyboardInterrupt

    prev_sigterm = signal.signal(signal.SIGTERM, _on_sigterm)
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        signal.signal(signal.SIGTERM, prev_sigterm)
        server.shutdown()
        server.server_close()
        runtime.stop()
        summary = runtime.build_session_summary(endpoint_label=f"Web Dashboard :{actual_port}")
        if runtime.config.log_json:
            log.info("Session summary: %s", json.dumps(summary))
        else:
            use_color = should_use_color(
                sys.stdout,
                no_color=runtime.config.no_color,
                force_color=runtime.config.force_color,
            )
            print(format_session_summary(summary, use_color=use_color), flush=True)
