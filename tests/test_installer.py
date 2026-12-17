"""Unit tests for Linux desktop/systemd installer and portable .pyz zipapp builder."""

from __future__ import annotations

import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sniff_sniff.installer import (
    DESKTOP_FILENAME,
    SERVICE_NAME,
    build_portable_pyz,
    generate_desktop_entry,
    generate_systemd_unit,
    install_service,
    uninstall_service,
)
from sniff_sniff.versioning import REPO_ROOT


class TestInstallerAndZipapp(unittest.TestCase):
    def test_generate_desktop_and_systemd_templates(self) -> None:
        desktop = generate_desktop_entry(REPO_ROOT, python_exe="/usr/bin/python3", port=9000)
        self.assertIn("[Desktop Entry]", desktop)
        self.assertIn("favicon.svg", desktop)
        self.assertIn("--port 9000", desktop)

        unit = generate_systemd_unit(
            REPO_ROOT, python_exe="/usr/bin/python3", port=9000, mode="laptop"
        )
        self.assertIn("[Unit]", unit)
        self.assertIn("[Service]", unit)
        self.assertIn("--mode laptop", unit)
        self.assertIn("--port 9000", unit)

    def test_install_dry_run_write_and_uninstall_in_temp_home(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = Path(tmp)

            preview = install_service(
                desktop=True, systemd=True, port=8765, dry_run=True, home_dir=fake_home
            )
            self.assertTrue(preview["dry_run"])
            self.assertEqual(preview["written"], [])
            self.assertEqual(len(preview["previews"]), 2)

            applied = install_service(
                desktop=True, systemd=False, port=8765, dry_run=False, home_dir=fake_home
            )
            desktop_file = fake_home / ".local" / "share" / "applications" / DESKTOP_FILENAME
            self.assertTrue(desktop_file.is_file())
            self.assertEqual(applied["written"], [str(desktop_file)])

            # Write a synthetic unit file too and test uninstall_service cleans both
            unit_file = fake_home / ".config" / "systemd" / "user" / SERVICE_NAME
            unit_file.parent.mkdir(parents=True, exist_ok=True)
            unit_file.write_text("[Unit]\nDescription=test\n", encoding="utf-8")

            removed = uninstall_service(desktop=True, systemd=True, home_dir=fake_home)
            self.assertEqual(len(removed), 2)
            self.assertFalse(desktop_file.exists())
            self.assertFalse(unit_file.exists())

    def test_build_portable_pyz_contains_assets_and_docs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_pyz = Path(tmp) / "sniff-test.pyz"
            built = build_portable_pyz(output_path=out_pyz, repo_root=REPO_ROOT)
            self.assertEqual(built, out_pyz)
            self.assertTrue(out_pyz.is_file())
            self.assertGreater(out_pyz.stat().st_size, 50_000)

            with zipfile.ZipFile(out_pyz, "r") as zf:
                names = set(zf.namelist())
                self.assertIn("__main__.py", names)
                self.assertIn("sniff_sniff/web/static/favicon.svg", names)
                self.assertIn("sniff_sniff/web/static/index.html", names)
                self.assertIn("sniff_sniff/web/bundled_docs/README.md", names)
                self.assertIn("sniff_sniff/web/bundled_docs/docs/README.md", names)
                self.assertIn("sniff_sniff/web/bundled_docs/docs/sensors/esp32-csi.md", names)
                self.assertIn("sniff_sniff/web/bundled_docs/docs/api/openapi.yaml", names)


if __name__ == "__main__":
    unittest.main()
