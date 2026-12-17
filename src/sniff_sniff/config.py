"""Typed configuration models and sensor profiles for Sniff Sniff."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

RunMode = Literal["auto", "laptop", "phone", "hybrid"]

INTERFACE_NAME_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,32}$")
ADB_TARGET_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,128}$")


@dataclass(frozen=True)
class DetectorProfile:
    """Signal-processing parameters tuned for a specific receiver class."""

    baseline_window: int = 30
    jitter_window: int = 6
    warmup_samples: int = 8
    delta_enter: float = 2.5
    delta_exit: float = 1.5
    std_enter: float = 1.2
    std_exit: float = 0.8
    exit_cooldown_s: float = 1.0
    settle_std: float = 0.45
    settle_seconds: float = 4.5
    stale_after_s: float = 5.0

    def with_overrides(
        self,
        *,
        delta_enter: float | None = None,
        std_enter: float | None = None,
    ) -> DetectorProfile:
        """Return a copy with validated threshold overrides preserving hysteresis."""
        new_delta = self.delta_enter if delta_enter is None else max(0.5, float(delta_enter))
        new_std = self.std_enter if std_enter is None else max(0.2, float(std_enter))
        return DetectorProfile(
            baseline_window=self.baseline_window,
            jitter_window=self.jitter_window,
            warmup_samples=self.warmup_samples,
            delta_enter=new_delta,
            delta_exit=round(min(self.delta_exit, new_delta * 0.65), 2),
            std_enter=new_std,
            std_exit=round(min(self.std_exit, new_std * 0.65), 2),
            exit_cooldown_s=self.exit_cooldown_s,
            settle_std=self.settle_std,
            settle_seconds=self.settle_seconds,
            stale_after_s=self.stale_after_s,
        )


LAPTOP_PROFILE = DetectorProfile(
    baseline_window=30,
    jitter_window=6,
    warmup_samples=8,
    delta_enter=2.5,
    delta_exit=1.5,
    std_enter=1.2,
    std_exit=0.8,
    exit_cooldown_s=1.0,
    settle_std=0.45,
    settle_seconds=4.0,
    stale_after_s=4.5,
)

ANDROID_ADB_PROFILE = DetectorProfile(
    baseline_window=25,
    jitter_window=6,
    warmup_samples=6,
    delta_enter=2.5,
    delta_exit=1.5,
    std_enter=1.2,
    std_exit=0.8,
    exit_cooldown_s=1.2,
    settle_std=0.45,
    settle_seconds=6.5,
    stale_after_s=6.0,
)

WATCHLIST_PROFILE = DetectorProfile(
    baseline_window=15,
    jitter_window=4,
    warmup_samples=3,
    delta_enter=3.0,
    delta_exit=1.8,
    std_enter=1.5,
    std_exit=0.9,
    exit_cooldown_s=4.0,
    settle_std=0.6,
    settle_seconds=16.0,
    stale_after_s=20.0,
)


@dataclass
class AppConfig:
    """Top-level runtime configuration for CLI and web server modes."""

    mode: RunMode = "auto"
    interface: str | None = None
    adb_targets: list[str] = field(default_factory=list)
    adb_all: bool = False
    adb_discover: bool = True
    adb_ports: tuple[int, ...] = (5555,)
    interval_s: float = 0.30
    host: str | None = None
    port: int = 8765
    lan: bool = False
    log_dir: Path = field(default_factory=lambda: Path("logs"))
    enable_logging: bool = True
    max_log_bytes: int = 10 * 1024 * 1024
    enable_ping: bool = True
    delta_enter: float | None = None
    std_enter: float | None = None
    duration_s: float = 0.0
    no_clear: bool = False
    notify_desktop: bool = False
    webhook_url: str | None = None
    alert_cooldown_s: float = 15.0
    log_level: str = "info"
    log_json: bool = False
    log_http: bool = False
    no_color: bool = False
    force_color: bool = False
    esp32_udp_port: int | None = None
    esp32_serial: str | None = None
    occupancy_hold_s: float = 120.0

    def resolve_bind_host(self) -> str:
        """Bind loopback in standalone laptop mode unless --lan, hybrid, or phone mode is active."""
        if self.host:
            return self.host
        if self.lan or self.mode in ("hybrid", "phone"):
            return "0.0.0.0"
        return "127.0.0.1"


def validate_interface_name(name: str) -> str:
    """Validate a Linux network interface identifier to prevent invalid arguments."""
    cleaned = name.strip()
    if not INTERFACE_NAME_RE.match(cleaned):
        raise ValueError(f"Invalid wireless interface name: {name!r}")
    return cleaned


def validate_adb_target(target: str) -> str:
    """Validate an ADB serial or host:port string."""
    cleaned = target.strip()
    if not ADB_TARGET_RE.match(cleaned):
        raise ValueError(f"Invalid ADB target identifier: {target!r}")
    return cleaned
