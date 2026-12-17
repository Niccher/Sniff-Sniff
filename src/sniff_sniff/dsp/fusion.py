"""Multi-sensor room fusion engine and motion event timeline."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from sniff_sniff.dsp.detector import AdaptiveMotionDetector, DetectorSnapshot, EventKind

RoomState = Literal["OFFLINE", "CALIBRATING", "STILL", "MOTION", "MULTI_PATH_MOTION"]
PresenceState = Literal[
    "NO_SIGNAL",
    "LEARNING",
    "CLEAR_EMPTY",
    "OCCUPIED_QUIET",
    "MOTION",
    "ACTIVE_MULTI",
]

PRESENCE_LABELS: dict[PresenceState, str] = {
    "NO_SIGNAL": "No Signal",
    "LEARNING": "Learning Room…",
    "CLEAR_EMPTY": "Clear / Likely Empty",
    "OCCUPIED_QUIET": "Occupied / Quiet",
    "MOTION": "Motion Detected",
    "ACTIVE_MULTI": "Active Movement (All Zones)",
}


@dataclass(frozen=True)
class MotionEvent:
    """Timestamped transition event emitted by any sensor."""

    timestamp: str
    elapsed_s: float
    sensor_id: str
    sensor_label: str
    kind: EventKind
    rssi: float | None
    delta: float | None
    message: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "elapsed_s": round(self.elapsed_s, 2),
            "sensor_id": self.sensor_id,
            "sensor_label": self.sensor_label,
            "kind": self.kind,
            "rssi": None if self.rssi is None else round(self.rssi, 1),
            "delta": None if self.delta is None else round(self.delta, 2),
            "message": self.message,
        }


@dataclass(frozen=True)
class RoomSnapshot:
    """Combined room-level view across all active receivers."""

    timestamp: str
    elapsed_s: float
    room_state: RoomState
    intensity: int
    active_motion_paths: list[str]
    sensors: list[dict[str, Any]]
    latest_event: dict[str, Any] | None = None
    presence_state: PresenceState = "NO_SIGNAL"
    presence_label: str = "No Signal"
    quiet_for_s: float | None = None
    occupancy_hold_s: float = 120.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "elapsed_s": round(self.elapsed_s, 2),
            "room_state": self.room_state,
            "presence_state": self.presence_state,
            "presence_label": self.presence_label,
            "quiet_for_s": None if self.quiet_for_s is None else round(self.quiet_for_s, 1),
            "occupancy_hold_s": round(self.occupancy_hold_s, 1),
            "intensity": self.intensity,
            "active_motion_paths": self.active_motion_paths,
            "sensors": self.sensors,
            "latest_event": self.latest_event,
        }


class RoomFusionEngine:
    """Aggregates 1..N AdaptiveMotionDetectors into a unified room status."""

    def __init__(self, max_events: int = 100, *, occupancy_hold_s: float = 120.0) -> None:
        self._detectors: dict[str, AdaptiveMotionDetector] = {}
        self._events: deque[MotionEvent] = deque(maxlen=max_events)
        self._occupancy_hold_s: float = max(15.0, min(3600.0, float(occupancy_hold_s)))
        self._last_motion_elapsed_s: float | None = None

    @property
    def occupancy_hold_s(self) -> float:
        return self._occupancy_hold_s

    def set_occupancy_hold(self, seconds: float) -> float:
        """Update the hold window (seconds) before Occupied/Quiet transitions to Clear/Likely Empty."""
        self._occupancy_hold_s = max(15.0, min(3600.0, float(seconds)))
        return self._occupancy_hold_s

    def register(self, detector: AdaptiveMotionDetector) -> None:
        self._detectors[detector.sensor_id] = detector

    @property
    def detectors(self) -> list[AdaptiveMotionDetector]:
        return list(self._detectors.values())

    @property
    def events(self) -> list[MotionEvent]:
        return list(self._events)

    def get_detector(self, sensor_id: str) -> AdaptiveMotionDetector | None:
        return self._detectors.get(sensor_id)

    def recalibrate_all(self) -> None:
        for det in self._detectors.values():
            det.recalibrate()

    def update_thresholds_all(
        self,
        *,
        delta_enter: float | None = None,
        std_enter: float | None = None,
    ) -> dict[str, dict[str, float]]:
        result: dict[str, dict[str, float]] = {}
        for sid, det in self._detectors.items():
            prof = det.update_thresholds(delta_enter=delta_enter, std_enter=std_enter)
            result[sid] = {
                "delta_enter": prof.delta_enter,
                "delta_exit": prof.delta_exit,
                "std_enter": prof.std_enter,
                "std_exit": prof.std_exit,
            }
        return result

    def ingest(
        self,
        sensor_id: str,
        rssi: float,
        now: float,
        elapsed_s: float,
        *,
        bssid: str = "",
        ssid: str = "",
        freq_mhz: int | None = None,
        tx_mbps: float | None = None,
        rx_mbps: float | None = None,
        tx_retries: int | None = None,
    ) -> tuple[DetectorSnapshot, MotionEvent | None]:
        det = self._detectors[sensor_id]
        snap, ev_kind = det.update(
            rssi,
            now,
            bssid=bssid,
            ssid=ssid,
            freq_mhz=freq_mhz,
            tx_mbps=tx_mbps,
            rx_mbps=rx_mbps,
            tx_retries=tx_retries,
        )
        created: MotionEvent | None = None
        if ev_kind is not None:
            created = self._record_event(det, snap, ev_kind, elapsed_s)
        return snap, created

    def record_marker(self, note: str, elapsed_s: float) -> MotionEvent:
        """Record a user-initiated experiment bookmark in the event timeline."""
        cleaned = note.strip() or "Experiment marker"
        ev = MotionEvent(
            timestamp=datetime.now().isoformat(timespec="seconds"),
            elapsed_s=elapsed_s,
            sensor_id="user",
            sensor_label="Bookmark",
            kind="MARKER",
            rssi=None,
            delta=None,
            message=f"Marker: {cleaned}",
        )
        self._events.append(ev)
        return ev

    def mark_health(
        self,
        sensor_id: str,
        now: float,
        *,
        online: bool,
        error: str | None = None,
    ) -> DetectorSnapshot:
        return self._detectors[sensor_id].mark_health(now, online=online, error=error)

    def _record_event(
        self,
        det: AdaptiveMotionDetector,
        snap: DetectorSnapshot,
        kind: EventKind,
        elapsed_s: float,
    ) -> MotionEvent:
        ts = datetime.now().isoformat(timespec="seconds")
        delta_txt = f"Δ{snap.delta:.1f} dB" if snap.delta is not None else "n/a"
        if kind == "MOTION_START":
            msg = f"{det.label}: motion detected ({snap.rssi:.0f} dBm, {delta_txt})"
        elif kind == "MOTION_END":
            msg = f"{det.label}: returned to still ({snap.rssi:.0f} dBm)"
        elif kind == "RECALIBRATED":
            msg = f"{det.label}: auto-recalibrated baseline to {snap.baseline:.1f} dBm"
        else:
            msg = f"{det.label}: AP BSSID changed to {snap.bssid or 'new AP'}, recalibrating"

        ev = MotionEvent(
            timestamp=ts,
            elapsed_s=elapsed_s,
            sensor_id=det.sensor_id,
            sensor_label=det.label,
            kind=kind,
            rssi=snap.rssi,
            delta=snap.delta,
            message=msg,
        )
        self._events.append(ev)
        return ev

    def build_snapshot(self, elapsed_s: float, latest_event: MotionEvent | None = None) -> RoomSnapshot:
        snaps = [det.snapshot for det in self._detectors.values()]
        motion_paths = [s.label for s in snaps if s.state == "MOTION"]
        calibrating = any(s.state == "CALIBRATING" for s in snaps)
        still_any = any(s.state == "STILL" for s in snaps)

        if len(motion_paths) >= 2:
            room_state: RoomState = "MULTI_PATH_MOTION"
            self._last_motion_elapsed_s = elapsed_s
            presence_state: PresenceState = "ACTIVE_MULTI"
            quiet_for_s: float | None = 0.0
        elif len(motion_paths) == 1:
            room_state = "MOTION"
            self._last_motion_elapsed_s = elapsed_s
            presence_state = "MOTION"
            quiet_for_s = 0.0
        elif calibrating:
            room_state = "CALIBRATING"
            presence_state = "LEARNING"
            quiet_for_s = None
        elif still_any:
            room_state = "STILL"
            if self._last_motion_elapsed_s is not None:
                quiet_for_s = max(0.0, elapsed_s - self._last_motion_elapsed_s)
                presence_state = (
                    "OCCUPIED_QUIET" if quiet_for_s < self._occupancy_hold_s else "CLEAR_EMPTY"
                )
            else:
                quiet_for_s = max(0.0, elapsed_s)
                presence_state = "CLEAR_EMPTY"
        else:
            room_state = "OFFLINE"
            presence_state = "NO_SIGNAL"
            quiet_for_s = None

        max_intensity = max((s.intensity for s in snaps), default=0)
        return RoomSnapshot(
            timestamp=datetime.now().isoformat(timespec="milliseconds"),
            elapsed_s=elapsed_s,
            room_state=room_state,
            intensity=max_intensity,
            active_motion_paths=motion_paths,
            sensors=[s.to_dict() for s in snaps],
            latest_event=latest_event.to_dict() if latest_event else None,
            presence_state=presence_state,
            presence_label=PRESENCE_LABELS[presence_state],
            quiet_for_s=quiet_for_s,
            occupancy_hold_s=self._occupancy_hold_s,
        )
