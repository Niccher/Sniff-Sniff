"""Integration tests for the HTTP + SSE web dashboard server using offline CSV replay."""

from __future__ import annotations

import http.client
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sniff_sniff.config import AppConfig
from sniff_sniff.runtime import MonitoringRuntime
from sniff_sniff.web.server import create_web_server

FIXTURE_CSV = Path(__file__).resolve().parent / "fixtures" / "sample_session.csv"


class TestWebDashboardApi(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.log_dir = Path(self._tmp.name)
        (self.log_dir / "sample_session.csv").write_text(
            FIXTURE_CSV.read_text(encoding="utf-8"), encoding="utf-8"
        )
        cfg = AppConfig(
            mode="laptop",
            enable_logging=False,
            log_dir=self.log_dir,
            interval_s=0.05,
        )
        self.runtime = MonitoringRuntime(
            cfg,
            replay_csv=FIXTURE_CSV,
            replay_speed=20.0,
            replay_loop=True,
        )
        self.runtime.start_background_loop()
        self.server = create_web_server(self.runtime, "127.0.0.1", 0)
        self.port = self.server.server_address[1]
        self._thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self._thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.runtime.stop()
        self._tmp.cleanup()

    def _request(
        self,
        method: str,
        path: str,
        body: dict[str, object] | None = None,
    ) -> tuple[int, str]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        try:
            headers: dict[str, str] = {}
            payload: bytes | None = None
            if body is not None:
                payload = json.dumps(body).encode("utf-8")
                headers["Content-Type"] = "application/json"
            conn.request(method, path, body=payload, headers=headers)
            res = conn.getresponse()
            return res.status, res.read().decode("utf-8")
        finally:
            conn.close()

    def test_static_and_status_endpoints(self) -> None:
        status, html = self._request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("Sniff Sniff", html)
        self.assertIn("/vendor/bootstrap/bootstrap.min.css", html)
        self.assertIn("/vendor/bootstrap-icons/bootstrap-icons.min.css", html)

        # Verify vendored Bootstrap, icon, and offline QR assets serve cleanly
        for asset in (
            "/vendor/bootstrap/bootstrap.min.css",
            "/vendor/bootstrap/bootstrap.bundle.min.js",
            "/vendor/bootstrap-icons/bootstrap-icons.min.css",
            "/qr.js",
        ):
            code, _ = self._request("GET", asset)
            self.assertEqual(code, 200, f"Expected 200 for {asset}")

        # Verify cache-busting query string, theme toggle, chipset banner, favicon, 2D room grid & logs modal
        self.assertNotIn("{{ASSET_VERSION}}", html)
        self.assertNotIn("{{COMMIT_HASH}}", html)
        self.assertIn("Commit", html)
        self.assertIn("btnThemeToggle", html)
        self.assertIn("chipsetVerdictBanner", html)
        self.assertIn('rel="icon"', html)
        self.assertIn("roomGridCanvas", html)
        self.assertIn("logsModal", html)
        self.assertIn("labelModeGroup", html)
        self.assertIn("sensitivityMarginWrap", html)
        self.assertIn("occupancyHoldSelect", html)

        # Verify live OpenAPI 3.0.3 YAML endpoint
        openapi_code, openapi_yaml = self._request("GET", "/api/openapi.yaml")
        self.assertEqual(openapi_code, 200)
        self.assertIn("openapi: 3.0.3", openapi_yaml)
        self.assertIn("/api/status:", openapi_yaml)

        # Verify SVG & ICO favicon routes
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        try:
            conn.request("GET", "/favicon.svg")
            res = conn.getresponse()
            svg_body = res.read().decode("utf-8")
            self.assertEqual(res.status, 200)
            self.assertIn("image/svg+xml", res.getheader("Content-Type", ""))
            self.assertIn("<svg", svg_body)
        finally:
            conn.close()

        ico_code, _ = self._request("GET", "/favicon.ico")
        self.assertEqual(ico_code, 200)

        # Verify live system logs API endpoint
        logs_code, logs_text = self._request("GET", "/api/logs?level=ALL&limit=50")
        self.assertEqual(logs_code, 200)
        logs_payload = json.loads(logs_text)
        self.assertIn("logs", logs_payload)
        self.assertIsInstance(logs_payload["logs"], list)

        # Verify static traversal is blocked
        bad_code, _ = self._request("GET", "/vendor/../../pyproject.toml")
        self.assertIn(bad_code, (403, 404))

        status, text = self._request("GET", "/api/status")
        self.assertEqual(status, 200)
        data = json.loads(text)
        self.assertEqual(data["mode"], "replay")
        self.assertIn("build", data)
        self.assertIn("commit_hash", data["build"])
        self.assertIn("verdict", data["network_card"])
        self.assertIn("thresholds", data)
        self.assertIn("kpis", data)
        self.assertIn("sensor_stickers", data)

    def test_auto_port_fallback_binds_next_free_port(self) -> None:
        # Attempt to bind the exact port already occupied by self.server with auto_port_fallback=True
        srv2 = create_web_server(self.runtime, "127.0.0.1", self.port, auto_port_fallback=True)
        try:
            self.assertGreater(srv2.server_address[1], self.port)
        finally:
            srv2.server_close()

    def test_docs_hub_and_live_sse_stream(self) -> None:
        code, docs_html = self._request("GET", "/docs?page=architecture")
        self.assertEqual(code, 200)
        self.assertIn("Architecture", docs_html)
        self.assertNotIn("{{COMMIT_HASH}}", docs_html)
        # Light-theme regression checks: active nav item must NOT carry bg-transparent, footer uses text-body-emphasis
        self.assertNotIn('bg-transparent py-1 px-3 small active', docs_html)
        self.assertIn('py-1 px-3 small active', docs_html)
        self.assertIn('text-body-emphasis', docs_html)
        self.assertNotIn('class="text-light"', docs_html)

        code, docs_json = self._request("GET", "/api/docs?page=changelog")
        self.assertEqual(code, 200)
        parsed = json.loads(docs_json)
        self.assertEqual(parsed["slug"], "changelog")
        self.assertIn("0.2.0", parsed["html"])

        # Live SSE stream check: verify `event: init` and at least one `event: tick`
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        try:
            conn.request("GET", "/api/events")
            res = conn.getresponse()
            self.assertEqual(res.status, 200)
            self.assertIn("text/event-stream", res.getheader("Content-Type", ""))
            seen_events: set[str] = set()
            for _ in range(20):
                line = res.readline().decode("utf-8", errors="ignore").strip()
                if line.startswith("event: "):
                    seen_events.add(line.split("event: ", 1)[1])
                if {"init", "tick"}.issubset(seen_events):
                    break
            self.assertIn("init", seen_events)
            self.assertIn("tick", seen_events)
        finally:
            conn.close()

    def test_marker_network_and_scan_endpoints(self) -> None:
        status, text = self._request("POST", "/api/marker", {"note": "Walked past desk"})
        self.assertEqual(status, 200)
        body = json.loads(text)
        self.assertTrue(body["ok"])
        self.assertEqual(body["marker"]["note"], "Walked past desk")

        status, text = self._request("GET", "/api/status")
        self.assertEqual(status, 200)
        st = json.loads(text)
        self.assertEqual(len(st["markers"]), 1)

        status, text = self._request("GET", "/api/network?sweep=0")
        self.assertEqual(status, 200)
        net = json.loads(text)
        self.assertIn("network_card", net)
        self.assertIn("lan_devices", net)
        self.assertIn("adb_devices", net)

        status, text = self._request("GET", "/api/scan")
        self.assertEqual(status, 200)
        self.assertIn("aps", json.loads(text))

        # Watchlist add / list / remove / invalid BSSID
        status, text = self._request(
            "POST",
            "/api/watchlist",
            {"action": "add", "bssid": "ec:a2:a0:13:e8:a9", "ssid": "NeighborNet"},
        )
        self.assertEqual(status, 200)
        wl = json.loads(text)["watchlist"]
        self.assertEqual(len(wl), 1)
        self.assertEqual(wl[0]["bssid"], "ec:a2:a0:13:e8:a9")

        status, text = self._request("GET", "/api/watchlist")
        self.assertEqual(status, 200)
        self.assertEqual(len(json.loads(text)["watchlist"]), 1)

        bad_status, _ = self._request(
            "POST", "/api/watchlist", {"action": "add", "bssid": "not-a-mac"}
        )
        self.assertEqual(bad_status, 400)

        status, text = self._request("POST", "/api/watchlist", {"action": "clear"})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(text)["watchlist"], [])

    def test_config_update_and_validation(self) -> None:
        status, text = self._request(
            "POST",
            "/api/config",
            {"delta_enter": 3.5, "std_enter": 1.6, "occupancy_hold_s": 300},
        )
        self.assertEqual(status, 200)
        body = json.loads(text)
        self.assertTrue(body["ok"])
        self.assertEqual(body["thresholds"]["laptop"]["delta_enter"], 3.5)
        self.assertEqual(body["occupancy_hold_s"], 300.0)

        bad_status, _ = self._request("POST", "/api/config", {"delta_enter": 99.0})
        self.assertEqual(bad_status, 400)

        bad_hold, _ = self._request("POST", "/api/config", {"occupancy_hold_s": 5.0})
        self.assertEqual(bad_hold, 400)

    def test_sessions_list_load_and_recalibrate(self) -> None:
        status, text = self._request("GET", "/api/sessions")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(text)["sessions"][0]["filename"], "sample_session.csv")

        status, text = self._request("GET", "/api/sessions/sample_session.csv")
        self.assertEqual(status, 200)
        series = json.loads(text)
        self.assertEqual(series["sensor_ids"], ["laptop", "phone"])
        self.assertEqual(series["total_rows"], 14)

        status, text = self._request("POST", "/api/recalibrate")
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(text)["ok"])


if __name__ == "__main__":
    unittest.main()
