"""Adaptive RSSI motion detector with hysteresis, BSSID roam reset, and auto-settle."""

from __future__ import annotations

import statistics
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Literal

from sniff_sniff.config import DetectorProfile

SensorState = Literal["WAITING", "CALIBRATING", "STILL", "MOTION", "STALE", "OFFLINE"]
EventKind = Literal["MOTION_START", "MOTION_END", "RECALIBRATED", "BSSID_ROAM", "MARKER"]


@dataclass
class DetectorSnapshot:
    """Point-in-time state for one RF receiver."""

    sensor_id: str
    label: str
    kind: str
    rssi: float | None = None
    baseline: float | None = None
    delta: float | None = None
    std: float | None = None
    intensity: int = 0
    state: SensorState = "WAITING"
    bssid: str = ""
    ssid: str = ""
    freq_mhz: int | None = None
    tx_mbps: float | None = None
    rx_mbps: float | None = None
    tx_retries: int | None = None
    max_delta: float = 0.0
    avg_rssi: float | None = None
    samples_seen: int = 0
    motion_samples: int = 0
    motion_count: int = 0
    recalibrated_count: int = 0
    last_update: float = 0.0
    error: str | None = None
    history: deque[float] = field(default_factory=lambda: deque(maxlen=60))

    def to_dict(self) -> dict[str, Any]:
        return {
            "sensor_id": self.sensor_id,
            "label": self.label,
            "kind": self.kind,
            "rssi": None if self.rssi is None else round(self.rssi, 2),
            "baseline": None if self.baseline is None else round(self.baseline, 2),
            "delta": None if self.delta is None else round(self.delta, 2),
            "std": None if self.std is None else round(self.std, 2),
            "intensity": self.intensity,
            "state": self.state,
            "bssid": self.bssid,
            "ssid": self.ssid,
            "freq_mhz": self.freq_mhz,
            "tx_mbps": None if self.tx_mbps is None else round(self.tx_mbps, 1),
            "rx_mbps": None if self.rx_mbps is None else round(self.rx_mbps, 1),
            "tx_retries": self.tx_retries,
            "max_delta": round(self.max_delta, 2),
            "avg_rssi": None if self.avg_rssi is None else round(self.avg_rssi, 1),
            "samples_seen": self.samples_seen,
            "motion_samples": self.motion_samples,
            "motion_count": self.motion_count,
            "recalibrated_count": self.recalibrated_count,
            "last_update": round(self.last_update, 3),
            "error": self.error,
        }


class AdaptiveMotionDetector:
    """Detects RF motion while avoiding baseline sticking and threshold flicker."""

    def __init__(
        self,
        sensor_id: str,
        label: str,
        kind: str,
        profile: DetectorProfile,
    ) -> None:
        self.sensor_id = sensor_id
        self.label = label
        self.kind = kind
        self.profile = profile

        self._baseline_buf: deque[float] = deque(maxlen=profile.baseline_window)
        self._jitter_buf: deque[float] = deque(maxlen=profile.jitter_window)
        self._calm_since: float | None = None
        self._flat_since: float | None = None
        self._last_bssid: str = ""
        self._rssi_sum: float = 0.0

        self.snapshot = DetectorSnapshot(sensor_id=sensor_id, label=label, kind=kind)

    def recalibrate(self) -> None:
        """Reset rolling windows so the detector re-learns the resting baseline."""
        self._baseline_buf.clear()
        self._jitter_buf.clear()
        self._calm_since = None
        self._flat_since = None
        self.snapshot.baseline = None
        self.snapshot.delta = None
        self.snapshot.std = None
        self.snapshot.intensity = 0
        self.snapshot.state = "CALIBRATING"

    def update_thresholds(
        self,
        *,
        delta_enter: float | None = None,
        std_enter: float | None = None,
    ) -> DetectorProfile:
        """Live-adjust sensitivity thresholds without dropping sensor history."""
        self.profile = self.profile.with_overrides(
            delta_enter=delta_enter,
            std_enter=std_enter,
        )
        return self.profile

    def _compute_intensity(self, delta: float, std: float) -> int:
        d_ratio = delta / max(self.profile.delta_enter, 0.5)
        s_ratio = std / max(self.profile.std_enter, 0.2)
        score = max(d_ratio, s_ratio) * 50.0
        return max(0, min(100, int(round(score))))

    def update(
        self,
        rssi: float,
        now: float,
        *,
        bssid: str = "",
        ssid: str = "",
        freq_mhz: int | None = None,
        tx_mbps: float | None = None,
        rx_mbps: float | None = None,
        tx_retries: int | None = None,
    ) -> tuple[DetectorSnapshot, EventKind | None]:
        """Ingest one RSSI sample and return updated state plus optional transition event."""
        snap = self.snapshot
        event: EventKind | None = None

        # Reset cleanly if the device roamed to a different AP BSSID
        if bssid and self._last_bssid and bssid.lower() != self._last_bssid.lower():
            self._last_bssid = bssid.lower()
            self.recalibrate()
            event = "BSSID_ROAM"
        elif bssid:
            self._last_bssid = bssid.lower()

        snap.rssi = rssi
        snap.last_update = now
        snap.error = None
        snap.samples_seen += 1
        self._rssi_sum += rssi
        snap.avg_rssi = self._rssi_sum / snap.samples_seen
        snap.history.append(rssi)
        if bssid:
            snap.bssid = bssid.lower()
        if ssid:
            snap.ssid = ssid
        if freq_mhz is not None:
            snap.freq_mhz = freq_mhz
        if tx_mbps is not None:
            snap.tx_mbps = tx_mbps
        if rx_mbps is not None:
            snap.rx_mbps = rx_mbps
        if tx_retries is not None:
            snap.tx_retries = tx_retries

        self._jitter_buf.append(rssi)
        std = statistics.pstdev(self._jitter_buf) if len(self._jitter_buf) > 1 else 0.0

        # Warmup phase
        if len(self._baseline_buf) < self.profile.warmup_samples:
            self._baseline_buf.append(rssi)
            baseline = statistics.median(self._baseline_buf)
            delta = abs(rssi - baseline)
            snap.baseline = baseline
            snap.delta = delta
            snap.std = std
            snap.intensity = 0
            snap.state = "CALIBRATING"
            return snap, event

        baseline = statistics.median(self._baseline_buf)
        delta = abs(rssi - baseline)
        snap.baseline = baseline
        snap.delta = delta
        snap.max_delta = max(snap.max_delta, delta)
        snap.std = std
        snap.intensity = self._compute_intensity(delta, std)

        was_motion = snap.state == "MOTION"
        enter_triggered = (delta >= self.profile.delta_enter) or (std >= self.profile.std_enter)
        below_exit = (delta < self.profile.delta_exit) and (std < self.profile.std_exit)

        if not was_motion:
            self._calm_since = None
            self._flat_since = None
            if enter_triggered:
                snap.state = "MOTION"
                snap.motion_count += 1
                snap.motion_samples += 1
                event = "MOTION_START"
            else:
                snap.state = "STILL"
                self._baseline_buf.append(rssi)
            return snap, event

        # Currently in MOTION: check auto-settle first (prevents baseline sticking at new plateau)
        if std <= self.profile.settle_std and delta >= self.profile.delta_exit:
            if self._flat_since is None:
                self._flat_since = now
            elif (now - self._flat_since) >= self.profile.settle_seconds:
                # Re-lock baseline onto the new steady plateau
                self._baseline_buf.clear()
                self._baseline_buf.extend(self._jitter_buf)
                while len(self._baseline_buf) < self.profile.warmup_samples:
                    self._baseline_buf.append(rssi)
                new_base = statistics.median(self._baseline_buf)
                snap.baseline = new_base
                snap.delta = abs(rssi - new_base)
                snap.intensity = self._compute_intensity(snap.delta, std)
                snap.state = "STILL"
                snap.recalibrated_count += 1
                self._flat_since = None
                self._calm_since = None
                return snap, "RECALIBRATED"
        else:
            self._flat_since = None

        # Normal hysteresis exit back to STILL
        if below_exit:
            if self._calm_since is None:
                self._calm_since = now
            elif (now - self._calm_since) >= self.profile.exit_cooldown_s:
                snap.state = "STILL"
                self._calm_since = None
                self._baseline_buf.append(rssi)
                return snap, "MOTION_END"
        else:
            self._calm_since = None

        snap.state = "MOTION"
        snap.motion_samples += 1
        return snap, event

    def mark_health(self, now: float, *, online: bool, error: str | None = None) -> DetectorSnapshot:
        """Update stale/offline state when fresh samples stop arriving."""
        snap = self.snapshot
        snap.error = error
        if not online:
            snap.state = "OFFLINE"
            snap.intensity = 0
            return snap
        if snap.last_update > 0 and (now - snap.last_update) > self.profile.stale_after_s:
            snap.state = "STALE"
            snap.intensity = 0
        return snap
