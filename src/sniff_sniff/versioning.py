"""Application version, API version, and live Git commit metadata helpers."""

from __future__ import annotations

import functools
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

APP_VERSION = "0.3.1"
API_VERSION = "1"

REPO_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class BuildInfo:
    """Immutable build & Git revision metadata exposed in CLI, API, and web footer."""

    version: str
    api_version: str
    commit_hash: str
    commit_date: str
    asset_version: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize build info for JSON REST and SSE responses."""
        return {
            "version": self.version,
            "api_version": self.api_version,
            "commit_hash": self.commit_hash,
            "commit_date": self.commit_date,
            "asset_version": self.asset_version,
        }


def _read_git_field(args: list[str], cwd: Path) -> str:
    """Run a read-only git inspection command safely, returning empty string on failure."""
    git_bin = shutil.which("git")
    if not git_bin:
        return ""
    try:
        out = subprocess.check_output(
            [git_bin, *args],
            cwd=str(cwd),
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=1.5,
        )
        return out.strip()
    except Exception:
        return ""


@functools.lru_cache(maxsize=1)
def get_build_info() -> BuildInfo:
    """Return cached application version and Git commit hash/date (safe without `.git`)."""
    commit_hash = _read_git_field(["rev-parse", "--short", "HEAD"], REPO_ROOT) or "dev"
    commit_date = _read_git_field(["show", "-s", "--format=%ci", "HEAD"], REPO_ROOT) or "unknown"
    asset_ver = f"{APP_VERSION}-{commit_hash}" if commit_hash != "dev" else APP_VERSION
    return BuildInfo(
        version=APP_VERSION,
        api_version=API_VERSION,
        commit_hash=commit_hash,
        commit_date=commit_date,
        asset_version=asset_ver,
    )
