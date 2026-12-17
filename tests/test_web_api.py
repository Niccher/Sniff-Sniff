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

        # Verify vendored Bootstrap & icon assets serve cleanly
        for asset in (
            "/vendor/bootstrap/bootstrap.min.css",
            "/vendor/bootstrap/bootstrap.bundle.min.js",
            "/vendor/bootstrap-icons/bootstrap-icons.min.css",
        ):
            code, _ = self._request("GET", asset)
            self.assertEqual(code, 200, f"Expected 200 for {asset}")

        # Verify static traversal is blocked
        bad_code, _ = self._request("GET", "/vendor/../../pyproject.toml")
        self.assertIn(bad_code, (403, 404))

        status, text = self._request("GET", "/api/status")
        self.assertEqual(status, 200)
        data = json.loads(text)
        self.assertEqual(data["mode"], "replay")
        self.assertIn("thresholds", data)
        self.assertIn("kpis", data)
        self.assertIn("sensor_stickers", data)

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

    def test_config_update_and_validation(self) -> None:
        status, text = self._request("POST", "/api/config", {"delta_enter": 3.5, "std_enter": 1.6})
        self.assertEqual(status, 200)
        body = json.loads(text)
        self.assertTrue(body["ok"])
        self.assertEqual(body["thresholds"]["laptop"]["delta_enter"], 3.5)

        bad_status, _ = self._request("POST", "/api/config", {"delta_enter": 99.0})
        self.assertEqual(bad_status, 400)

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
