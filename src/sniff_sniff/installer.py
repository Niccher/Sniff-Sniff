"""Linux desktop launcher, user-level systemd service installer, and portable .pyz zipapp builder."""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipapp
import zipfile
from pathlib import Path
from typing import Any

from sniff_sniff.versioning import APP_VERSION, REPO_ROOT

SERVICE_NAME = "sniff-sniff.service"
DESKTOP_FILENAME = "sniff-sniff.desktop"


def generate_desktop_entry(
    repo_root: Path,
    *,
    python_exe: str | None = None,
    port: int = 8765,
) -> str:
    """Render a freedesktop `.desktop` launcher using the custom Sniff Sniff SVG icon."""
    py = python_exe or sys.executable
    launcher = repo_root / "sniff"
    icon_path = repo_root / "src" / "sniff_sniff" / "web" / "static" / "favicon.svg"
    exec_cmd = f'"{py}" "{launcher}" run --lan --open --port {port}'
    return "\n".join(
        [
            "[Desktop Entry]",
            "Version=1.0",
            "Type=Application",
            "Name=Sniff Sniff (Wi-Fi Vision)",
            "Comment=Turn Wi-Fi signals into a local live RF motion & presence monitor",
            f"Exec={exec_cmd}",
            f"Path={repo_root}",
            f"Icon={icon_path}",
            "Terminal=true",
            "Categories=Network;Utility;System;",
            "Keywords=wifi;rssi;rf;motion;camera;monitor;",
            "",
        ]
    )


def generate_systemd_unit(
    repo_root: Path,
    *,
    python_exe: str | None = None,
    port: int = 8765,
    mode: str = "auto",
) -> str:
    """Render a user-level systemd unit file (no root/sudo required)."""
    py = python_exe or sys.executable
    launcher = repo_root / "sniff"
    return "\n".join(
        [
            "[Unit]",
            "Description=Sniff Sniff — Local Wi-Fi RF Motion & Presence Monitor",
            "After=network-online.target",
            "Wants=network-online.target",
            "",
            "[Service]",
            "Type=simple",
            f'WorkingDirectory={repo_root}',
            f'ExecStart="{py}" "{launcher}" run --mode {mode} --lan --port {port} --no-color',
            "Restart=on-failure",
            "RestartSec=5",
            "",
            "[Install]",
            "WantedBy=default.target",
            "",
        ]
    )


def install_service(
    *,
    desktop: bool = True,
    systemd: bool = False,
    port: int = 8765,
    mode: str = "auto",
    dry_run: bool = False,
    repo_root: Path = REPO_ROOT,
    home_dir: Path | None = None,
) -> dict[str, Any]:
    """Install Linux `.desktop` launcher and/or user `systemd` service."""
    home = home_dir or Path.home()
    written: list[str] = []
    previews: dict[str, str] = {}
    notes: list[str] = []

    if desktop:
        desktop_path = home / ".local" / "share" / "applications" / DESKTOP_FILENAME
        content = generate_desktop_entry(repo_root, port=port)
        previews[str(desktop_path)] = content
        if not dry_run:
            desktop_path.parent.mkdir(parents=True, exist_ok=True)
            desktop_path.write_text(content, encoding="utf-8")
            written.append(str(desktop_path))

    if systemd:
        unit_path = home / ".config" / "systemd" / "user" / SERVICE_NAME
        content = generate_systemd_unit(repo_root, port=port, mode=mode)
        previews[str(unit_path)] = content
        if not dry_run:
            unit_path.parent.mkdir(parents=True, exist_ok=True)
            unit_path.write_text(content, encoding="utf-8")
            written.append(str(unit_path))
            systemctl = shutil.which("systemctl")
            if systemctl:
                res1 = subprocess.run(
                    [systemctl, "--user", "daemon-reload"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    text=True,
                    check=False,
                )
                res2 = subprocess.run(
                    [systemctl, "--user", "enable", "--now", SERVICE_NAME],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    text=True,
                    check=False,
                )
                if res1.returncode == 0 and res2.returncode == 0:
                    notes.append(f"Enabled and started user service `{SERVICE_NAME}`.")
                else:
                    notes.append(
                        "Unit written, but `systemctl --user` could not activate it automatically. "
                        f"Run: systemctl --user daemon-reload && systemctl --user enable --now {SERVICE_NAME}"
                    )
            else:
                notes.append("`systemctl` not found; systemd unit file written without auto-enabling.")

    return {"dry_run": dry_run, "written": written, "previews": previews, "notes": notes}


def uninstall_service(
    *,
    desktop: bool = True,
    systemd: bool = True,
    home_dir: Path | None = None,
) -> list[str]:
    """Stop/disable user systemd service and remove installed launcher files."""
    home = home_dir or Path.home()
    removed: list[str] = []

    if systemd:
        systemctl = shutil.which("systemctl")
        if systemctl:
            subprocess.run(
                [systemctl, "--user", "disable", "--now", SERVICE_NAME],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
        unit_path = home / ".config" / "systemd" / "user" / SERVICE_NAME
        if unit_path.is_file():
            unit_path.unlink()
            removed.append(str(unit_path))

    if desktop:
        desktop_path = home / ".local" / "share" / "applications" / DESKTOP_FILENAME
        if desktop_path.is_file():
            desktop_path.unlink()
            removed.append(str(desktop_path))

    return removed


def build_portable_pyz(
    *,
    output_path: Path | None = None,
    repo_root: Path = REPO_ROOT,
) -> Path:
    """Package `src/sniff_sniff` + vendored Bootstrap assets + docs into a standalone `.pyz` file."""
    target = output_path or (repo_root / "dist" / "sniff-sniff.pyz")
    target.parent.mkdir(parents=True, exist_ok=True)
    src_pkg = repo_root / "src" / "sniff_sniff"
    if not src_pkg.is_dir():
        raise RuntimeError(f"Package directory not found: {src_pkg}")

    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp) / "stage"
        dst_pkg = stage / "sniff_sniff"
        shutil.copytree(
            src_pkg,
            dst_pkg,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"),
        )

        # Bundle real Markdown docs + OpenAPI spec preserving relative paths for `.pyz`
        bundled_docs = dst_pkg / "web" / "bundled_docs"
        bundled_docs.mkdir(parents=True, exist_ok=True)
        for top_file in (
            "README.md",
            "CHANGELOG.md",
            "CONTRIBUTING.md",
            "SECURITY.md",
            "CODE_OF_CONDUCT.md",
            "LICENSE",
        ):
            src_doc = repo_root / top_file
            if src_doc.is_file():
                shutil.copy2(src_doc, bundled_docs / top_file)
        docs_dir = repo_root / "docs"
        if docs_dir.is_dir():
            shutil.copytree(docs_dir, bundled_docs / "docs")

        # Write portable __main__.py entry that defaults bare invocation to `run --mode auto --lan`
        entry_main = stage / "__main__.py"
        entry_main.write_text(
            '"""Entry point for standalone sniff-sniff.pyz zipapp."""\n'
            "import sys\n"
            "from sniff_sniff.cli import main\n"
            'args = sys.argv[1:] or ["run", "--mode", "auto", "--lan"]\n'
            "raise SystemExit(main(args))\n",
            encoding="utf-8",
        )

        zipapp.create_archive(
            source=stage,
            target=target,
            interpreter="/usr/bin/env python3",
            compressed=True,
        )

    return target


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_release_artifacts(
    *,
    output_dir: Path | None = None,
    repo_root: Path = REPO_ROOT,
) -> dict[str, Any]:
    """Build versioned downloadable release bundles (.pyz, .tar.gz, .zip) and SHA256SUMS.txt."""
    out_dir = output_dir or (repo_root / "dist")
    out_dir.mkdir(parents=True, exist_ok=True)
    tag = f"v{APP_VERSION}"
    base = f"sniff-sniff-{tag}"

    pyz_path = build_portable_pyz(output_path=out_dir / f"{base}.pyz", repo_root=repo_root)
    tar_path = out_dir / f"{base}-portable.tar.gz"
    zip_path = out_dir / f"{base}-portable.zip"
    sums_path = out_dir / "SHA256SUMS.txt"

    run_sh = (
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        'DIR="$(cd "$(dirname "$0")" && pwd)"\n'
        f'exec python3 "$DIR/{pyz_path.name}" "${{@:-run}}" --lan --open\n'
    )
    run_bat = (
        "@echo off\r\n"
        f'python "%~dp0{pyz_path.name}" run --lan --open %*\r\n'
        "pause\r\n"
    )

    with tempfile.TemporaryDirectory() as tmp:
        bundle_dir = Path(tmp) / base
        bundle_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(pyz_path, bundle_dir / pyz_path.name)

        sh_file = bundle_dir / "run-sniff-sniff.sh"
        sh_file.write_text(run_sh, encoding="utf-8")
        sh_file.chmod(0o755)

        bat_file = bundle_dir / "run-sniff-sniff.bat"
        bat_file.write_text(run_bat, encoding="utf-8")

        for extra in ("README.md", "LICENSE", "CHANGELOG.md"):
            src = repo_root / extra
            if src.is_file():
                shutil.copy2(src, bundle_dir / extra)

        # Build .tar.gz (Linux / macOS)
        with tarfile.open(tar_path, "w:gz") as tf:
            for item in sorted(bundle_dir.iterdir()):
                if item.name == "run-sniff-sniff.bat":
                    continue
                tf.add(item, arcname=f"{base}/{item.name}")

        # Build .zip (Windows / macOS / cross-platform)
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for item in sorted(bundle_dir.iterdir()):
                zf.write(item, arcname=f"{base}/{item.name}")

    artifacts = [pyz_path, tar_path, zip_path]
    checksums: dict[str, str] = {}
    sum_lines: list[str] = []
    for art in artifacts:
        h = _sha256_file(art)
        checksums[art.name] = h
        sum_lines.append(f"{h}  {art.name}")
    sums_path.write_text("\n".join(sum_lines) + "\n", encoding="utf-8")

    return {
        "tag": tag,
        "output_dir": str(out_dir),
        "artifacts": [
            {"name": art.name, "path": str(art), "size_bytes": art.stat().st_size, "sha256": checksums[art.name]}
            for art in artifacts
        ],
        "checksums_file": str(sums_path),
    }
