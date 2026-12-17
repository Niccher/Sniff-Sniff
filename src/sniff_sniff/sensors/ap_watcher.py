"""Non-root Multi-AP signal watcher for tracking unconnected neighboring Wi-Fi routers."""

from __future__ import annotations

import re
import threading
import time
from collections.abc import Callable
from typing import Any

from sniff_sniff.config import WATCHLIST_PROFILE
from sniff_sniff.dsp.detector import AdaptiveMotionDetector
from sniff_sniff.sensors.scanner import AccessPoint

BSSID_RE = re.compile(r"^[0-9a-fA-F]{2}(?::[0-9a-fA-F]{2}){5}$")


def validate_bssid(raw: str) -> str:
    """Validate and normalize a colon-separated MAC/BSSID string."""
    cleaned = raw.strip().lower()
    if not BSSID_RE.match(cleaned):
        raise ValueError(f"Invalid BSSID format: {raw!r}")
    return cleaned


class MultiApWatcher:
    """
    Tracks RSSI baselines and disturbances across user-selected unconnected APs.

    The background polling thread stays completely idle (zero scans) whenever the
    watchlist is empty, and polls every `poll_interval_s` seconds once at least one
    BSSID is watched.
    """

    def __init__(
        self,
        scan_fn: Callable[[], list[AccessPoint]],
        on_update: Callable[[list[dict[str, Any]]], None],
        stop_event: threading.Event,
        *,
        poll_interval_s: float = 4.0,
        max_watched: int = 8,
    ) -> None:
        self._scan_fn = scan_fn
        self._on_update = on_update
        self._stop_event = stop_event
        self.poll_interval_s = max(2.0, poll_interval_s)
        self.max_watched = max_watched

        self._lock = threading.Lock()
        self._wake_event = threading.Event()
        self._detectors: dict[str, AdaptiveMotionDetector] = {}
        self._ssids: dict[str, str] = {}
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._run, name="ap-watcher", daemon=True)
        self._thread.start()

    def add(self, bssid: str, ssid: str = "") -> list[dict[str, Any]]:
        """Add an unconnected router BSSID to the active watchlist."""
        norm = validate_bssid(bssid)
        clean_ssid = ssid.strip()[:64] or "(hidden)"
        with self._lock:
            if norm not in self._detectors:
                if len(self._detectors) >= self.max_watched:
                    raise ValueError(f"Watchlist is full (maximum {self.max_watched} APs)")
                self._detectors[norm] = AdaptiveMotionDetector(
                    sensor_id=f"ap_{norm.replace(':', '')}",
                    label=clean_ssid,
                    kind="ap_watch",
                    profile=WATCHLIST_PROFILE,
                )
            self._ssids[norm] = clean_ssid
            items = self._snapshot_locked()
        self._wake_event.set()
        self._on_update(items)
        return items

    def remove(self, bssid: str) -> list[dict[str, Any]]:
        """Remove a router BSSID from the active watchlist."""
        norm = validate_bssid(bssid)
        with self._lock:
            self._detectors.pop(norm, None)
            self._ssids.pop(norm, None)
            items = self._snapshot_locked()
        self._on_update(items)
        return items

    def clear(self) -> list[dict[str, Any]]:
        """Clear all watched BSSIDs."""
        with self._lock:
            self._detectors.clear()
            self._ssids.clear()
            items: list[dict[str, Any]] = []
        self._on_update(items)
        return items

    def list_items(self) -> list[dict[str, Any]]:
        with self._lock:
            return self._snapshot_locked()

    def _snapshot_locked(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for bssid, det in self._detectors.items():
            s = det.snapshot
            items.append(
                {
                    "bssid": bssid,
                    "ssid": s.ssid or self._ssids.get(bssid, "(hidden)"),
                    "rssi": None if s.rssi is None else round(s.rssi, 1),
                    "baseline": None if s.baseline is None else round(s.baseline, 1),
                    "delta": None if s.delta is None else round(s.delta, 2),
                    "std": None if s.std is None else round(s.std, 2),
                    "freq_mhz": s.freq_mhz,
                    "state": s.state,
                    "samples_seen": s.samples_seen,
                    "motion_count": s.motion_count,
                }
            )
        return items

    def ingest_scan(self, aps: list[AccessPoint], *, now: float | None = None) -> list[dict[str, Any]]:
        """Feed one AP scan batch into all watched BSSID detectors (deterministic for tests)."""
        ts = time.time() if now is None else now
        best_by_bssid: dict[str, AccessPoint] = {}
        for ap in aps:
            key = ap.bssid.lower()
            prev = best_by_bssid.get(key)
            if prev is None or ap.rssi_dbm > prev.rssi_dbm:
                best_by_bssid[key] = ap

        with self._lock:
            for bssid, det in self._detectors.items():
                hit = best_by_bssid.get(bssid)
                if hit is not None:
                    det.update(
                        float(hit.rssi_dbm),
                        ts,
                        bssid=bssid,
                        ssid=hit.ssid,
                        freq_mhz=hit.freq_mhz or None,
                    )
                else:
                    det.mark_health(ts, online=True)
            items = self._snapshot_locked()

        self._on_update(items)
        return items

    def _run(self) -> None:
        while not self._stop_event.is_set():
            with self._lock:
                has_targets = bool(self._detectors)
            if not has_targets:
                self._wake_event.wait(timeout=1.0)
                self._wake_event.clear()
                continue

            try:
                aps = self._scan_fn()
                self.ingest_scan(aps)
            except Exception:
                pass

            self._wake_event.clear()
            # Sleep until next sweep unless stopped or newly woken
            deadline = time.time() + self.poll_interval_s
            while not self._stop_event.is_set() and time.time() < deadline:
                if self._wake_event.wait(timeout=0.5):
                    self._wake_event.clear()
                    break
