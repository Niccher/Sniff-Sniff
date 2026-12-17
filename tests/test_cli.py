"""Unit tests for CLI argument parsing, exit codes, and root `./sniff` shortcuts."""

from __future__ import annotations

import importlib.machinery
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from sniff_sniff.cli import build_parser, main as cli_main

FIXTURE_CSV = Path(__file__).resolve().parent / "fixtures" / "sample_session.csv"


def _load_root_launcher():
    loader = importlib.machinery.SourceFileLoader("sniff_launcher", str(ROOT / "sniff"))
    spec = importlib.util.spec_from_loader("sniff_launcher", loader)
    assert spec is not None
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class TestCliAndLauncher(unittest.TestCase):
    def test_parser_supports_all_modes_and_alert_flags(self) -> None:
        parser = build_parser()
        args = parser.parse_args(
            [
                "run",
                "--mode",
                "phone",
                "--port",
                "9000",
                "--notify",
                "--webhook",
                "http://127.0.0.1:9999/alert",
                "--alert-cooldown",
                "20",
            ]
        )
        self.assertEqual(args.command, "run")
        self.assertEqual(args.mode, "phone")
        self.assertEqual(args.port, 9000)
        self.assertTrue(args.notify)
        self.assertEqual(args.webhook, "http://127.0.0.1:9999/alert")
        self.assertEqual(args.alert_cooldown, 20.0)

        args_v4 = parser.parse_args(
            [
                "run",
                "--log-level",
                "debug",
                "--log-json",
                "--no-color",
                "--esp32-udp",
                "5566",
            ]
        )
        self.assertEqual(args_v4.log_level, "debug")
        self.assertTrue(args_v4.log_json)
        self.assertTrue(args_v4.no_color)
        self.assertEqual(args_v4.esp32_udp, 5566)

        args_svc = parser.parse_args(["install-service", "--desktop", "--systemd", "--dry-run"])
        self.assertEqual(args_svc.command, "install-service")
        self.assertTrue(args_svc.desktop)
        self.assertTrue(args_svc.systemd)
        self.assertTrue(args_svc.dry_run)

        args_pyz = parser.parse_args(["build-pyz", "--output", "/tmp/test.pyz"])
        self.assertEqual(args_pyz.command, "build-pyz")
        self.assertEqual(args_pyz.output, Path("/tmp/test.pyz"))

        args_rel = parser.parse_args(["build-release", "--output-dir", "/tmp/rel"])
        self.assertEqual(args_rel.command, "build-release")
        self.assertEqual(args_rel.output_dir, Path("/tmp/rel"))

    def test_root_launcher_shortcut_expansion(self) -> None:
        launcher = _load_root_launcher()
        self.assertEqual(launcher.expand_shortcuts([]), ["run", "--mode", "auto", "--lan"])
        self.assertEqual(launcher.expand_shortcuts(["laptop"]), ["run", "--mode", "laptop"])
        self.assertEqual(
            launcher.expand_shortcuts(["phone", "--port", "9001"]),
            ["run", "--mode", "phone", "--port", "9001"],
        )
        self.assertEqual(launcher.expand_shortcuts(["hybrid"]), ["run", "--mode", "hybrid"])
        self.assertEqual(launcher.expand_shortcuts(["doctor"]), ["doctor"])

    def test_cli_replay_success_and_missing_file_error(self) -> None:
        rc_ok = cli_main(["replay", str(FIXTURE_CSV), "--speed", "30", "--no-clear"])
        self.assertEqual(rc_ok, 0)

        rc_err = cli_main(["replay", "/nonexistent/path/missing.csv"])
        self.assertEqual(rc_err, 1)


if __name__ == "__main__":
    unittest.main()
