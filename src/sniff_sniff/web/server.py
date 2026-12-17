"""Zero-dependency local HTTP + SSE server for live desktop & mobile RF graphs."""

from __future__ import annotations

import json
import mimetypes
import queue
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from sniff_sniff.runtime import MonitoringRuntime
from sniff_sniff.storage.logger import list_sessions, load_session_series, resolve_safe_session_path

STATIC_DIR = Path(__file__).resolve().parent / "static"


class SniffHttpServer(ThreadingHTTPServer):
    """ThreadingHTTPServer carrying a reference to the MonitoringRuntime."""

    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, server_address: tuple[str, int], runtime: MonitoringRuntime) -> None:
        self.runtime = runtime
        super().__init__(server_address, DashboardRequestHandler)


class DashboardRequestHandler(BaseHTTPRequestHandler):
    """Handles static UI assets, JSON REST endpoints, and live SSE event streams."""

    server: SniffHttpServer

    def log_message(self, format: str, *args: object) -> None:
        # Suppress noisy per-request stderr logs while keeping server output clean
        return

    def _send_json(self, payload: Any, status: int = HTTPStatus.OK) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_static(self, filename: str) -> None:
        path = (STATIC_DIR / filename).resolve()
        if path.parent != STATIC_DIR.resolve() or not path.is_file():
            self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
            return
        mime, _ = mimetypes.guess_type(path.name)
        data = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{mime or 'application/octet-stream'}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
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
            # Send initial status immediately so the client renders without waiting
            init_data = json.dumps(self.server.runtime.get_status())
            self.wfile.write(f"event: init\ndata: {init_data}\n\n".encode("utf-8"))
            self.wfile.flush()

            while not self.server.runtime.stop_event.is_set():
                try:
                    tick = sub_q.get(timeout=10.0)
                    chunk = f"event: tick\ndata: {json.dumps(tick)}\n\n".encode("utf-8")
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

        if path in ("/", "/index.html"):
            self._send_static("index.html")
            return
        if path in ("/styles.css", "/app.js"):
            self._send_static(path.lstrip("/"))
            return
        if path == "/api/status":
            self._send_json(self.server.runtime.get_status())
            return
        if path == "/api/events":
            self._handle_sse()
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

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path == "/api/recalibrate":
            self.server.runtime.recalibrate()
            self._send_json({"ok": True, "message": "Recalibration triggered"})
            return

        if path == "/api/config":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 8192:
                    self._send_json({"error": "Invalid request body size"}, HTTPStatus.BAD_REQUEST)
                    return
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                delta_enter = body.get("delta_enter")
                std_enter = body.get("std_enter")
                if delta_enter is not None:
                    delta_enter = float(delta_enter)
                    if not (0.5 <= delta_enter <= 20.0):
                        raise ValueError("delta_enter must be between 0.5 and 20.0")
                if std_enter is not None:
                    std_enter = float(std_enter)
                    if not (0.2 <= std_enter <= 10.0):
                        raise ValueError("std_enter must be between 0.2 and 10.0")
                updated = self.server.runtime.update_thresholds(
                    delta_enter=delta_enter,
                    std_enter=std_enter,
                )
                self._send_json({"ok": True, "thresholds": updated})
            except (ValueError, TypeError, json.JSONDecodeError) as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return

        self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)


def create_web_server(runtime: MonitoringRuntime, host: str, port: int) -> SniffHttpServer:
    """Instantiate a configured SniffHttpServer without blocking."""
    return SniffHttpServer((host, port), runtime)


def serve_dashboard(runtime: MonitoringRuntime, host: str, port: int) -> None:
    """Start the background sensor runtime and serve the live web dashboard until interrupted."""
    server = create_web_server(runtime, host, port)
    runtime.start_background_loop()

    print(f"Sniff Sniff Web Dashboard [{runtime.effective_mode.upper()} mode]")
    print(f"  Local URL:  http://127.0.0.1:{port}")
    if host == "0.0.0.0" and runtime.lan_ip:
        print(f"  Phone URL:  http://{runtime.lan_ip}:{port}")
    elif host != "127.0.0.1":
        print(f"  Bind URL:   http://{host}:{port}")
    if runtime.logger.current_path:
        print(f"  CSV Log:    {runtime.logger.current_path}")
    for note in runtime.startup_notes:
        print(f"  Note:       {note}")
    print("Press Ctrl+C to stop.")

    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
        server.server_close()
        runtime.stop()
