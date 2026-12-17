"""CSV session replay sensor for deterministic testing, tuning, and offline demos."""

from __future__ import annotations

import csv
import threading
import time
from pathlib import Path

from sniff_sniff.config import ANDROID_ADB_PROFILE, DetectorProfile, LAPTOP_PROFILE
from sniff_sniff.sensors.base import BaseSensor, Sample


def detect_csv_sensor_columns(csv_path: Path) -> list[tuple[str, str, DetectorProfile]]:
    """Inspect a logged CSV header and discover available `(sensor_id, rssi_col, profile)` entries."""
    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.reader(fh)
        header = next(reader, [])

    sensors: list[tuple[str, str, DetectorProfile]] = []
    for col in header:
        if col.endswith("_rssi"):
            sid = col[: -len("_rssi")]
            profile = ANDROID_ADB_PROFILE if "phone" in sid.lower() else LAPTOP_PROFILE
            sensors.append((sid, col, profile))
    return sensors


class CsvReplaySensor(BaseSensor):
    """Replays one RSSI column from a recorded CSV log at configurable speed."""

    def __init__(
        self,
        csv_path: Path,
        sensor_id: str,
        rssi_column: str,
        stop_event: threading.Event,
        *,
        speed: float = 1.0,
        loop: bool = False,
        profile: DetectorProfile = LAPTOP_PROFILE,
    ) -> None:
        self.csv_path = csv_path
        self.rssi_column = rssi_column
        self.speed = max(0.1, speed)
        self.loop = loop
        self._finished = threading.Event()
        self._thread = threading.Thread(
            target=self._run,
            name=f"replay-{sensor_id}",
            daemon=True,
        )

        super().__init__(
            sensor_id=sensor_id,
            label=f"Replay ({sensor_id})",
            kind="replay",
            profile=profile,
            stop_event=stop_event,
        )

    @property
    def finished(self) -> bool:
        return self._finished.is_set()

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self.stop_event.set()

    def _run(self) -> None:
        try:
            while not self.stop_event.is_set():
                prev_elapsed: float | None = None
                with self.csv_path.open("r", encoding="utf-8", newline="") as fh:
                    reader = csv.DictReader(fh)
                    for row in reader:
                        if self.stop_event.is_set():
                            return
                        elapsed_raw = row.get("elapsed_s", "")
                        try:
                            elapsed = float(elapsed_raw)
                        except ValueError:
                            elapsed = 0.0 if prev_elapsed is None else prev_elapsed + 0.3

                        if prev_elapsed is not None:
                            dt = max(0.02, (elapsed - prev_elapsed) / self.speed)
                            if self.stop_event.wait(dt):
                                return
                        prev_elapsed = elapsed

                        val_str = (row.get(self.rssi_column) or "").strip()
                        if val_str:
                            try:
                                self._publish_sample(Sample(rssi=float(val_str), timestamp=time.time()))
                            except ValueError:
                                pass
                if not self.loop:
                    break
        finally:
            self._finished.set()
