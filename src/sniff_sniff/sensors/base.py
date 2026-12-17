"""Base abstractions for all Wi-Fi RSSI (and future CSI) sensors."""

from __future__ import annotations

import threading
from abc import ABC, abstractmethod
from dataclasses import dataclass

from sniff_sniff.config import DetectorProfile


@dataclass(frozen=True)
class Sample:
    """Single timestamped reading emitted by a sensor."""

    rssi: float
    timestamp: float
    bssid: str = ""
    ssid: str = ""
    freq_mhz: int | None = None
    tx_mbps: float | None = None
    rx_mbps: float | None = None
    tx_retries: int | None = None


class BaseSensor(ABC):
    """Thread-safe abstract base class for RF signal readers."""

    def __init__(
        self,
        sensor_id: str,
        label: str,
        kind: str,
        profile: DetectorProfile,
        stop_event: threading.Event,
    ) -> None:
        self.sensor_id = sensor_id
        self.label = label
        self.kind = kind
        self.profile = profile
        self.stop_event = stop_event
        self._lock = threading.Lock()
        self._latest: Sample | None = None
        self._online: bool = True
        self._error: str | None = None

    def _publish_sample(self, sample: Sample) -> None:
        with self._lock:
            self._latest = sample
            self._online = True
            self._error = None

    def _publish_error(self, message: str, *, online: bool = False) -> None:
        with self._lock:
            self._online = online
            self._error = message

    def read_latest(self) -> tuple[Sample | None, bool, str | None]:
        """Return (latest_sample, online, error_message)."""
        with self._lock:
            return self._latest, self._online, self._error

    @abstractmethod
    def start(self) -> None:
        """Start background sampling."""

    @abstractmethod
    def stop(self) -> None:
        """Stop background sampling and release child processes cleanly."""
