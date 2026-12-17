"""Shared multi-sensor monitoring runtime used by both CLI and Web Dashboard."""

from __future__ import annotations

import queue
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any

from sniff_sniff.config import ANDROID_ADB_PROFILE, AppConfig, LAPTOP_PROFILE
from sniff_sniff.doctor import detect_lan_ip
from sniff_sniff.dsp.detector import AdaptiveMotionDetector
from sniff_sniff.dsp.fusion import MotionEvent, RoomFusionEngine, RoomSnapshot
from sniff_sniff.sensors.android_adb import AndroidAdbSensor, discover_online_adb_targets
from sniff_sniff.sensors.base import BaseSensor
from sniff_sniff.sensors.laptop import LaptopWifiSensor, detect_gateway_ip
from sniff_sniff.sensors.replay import CsvReplaySensor, detect_csv_sensor_columns
from sniff_sniff.storage.logger import SessionLogger


class MonitoringRuntime:
    """Orchestrates sensors, DSP detectors, room fusion, CSV logging, and SSE subscribers."""

    def __init__(
        self,
        config: AppConfig,
        *,
        sensors: list[BaseSensor] | None = None,
        replay_csv: Path | None = None,
        replay_speed: float = 1.0,
        replay_loop: bool = False,
    ) -> None:
        self.config = config
        self.stop_event = threading.Event()
        self.fusion = RoomFusionEngine(max_events=150)
        self.sensors: list[BaseSensor] = []
        self.effective_mode: str = config.mode
        self.startup_notes: list[str] = []
        self.lan_ip: str | None = None

        self._lock = threading.Lock()
        self._history: deque[dict[str, Any]] = deque(maxlen=240)
        self._subscribers: set[queue.Queue[dict[str, Any]]] = set()
        self._last_sample_ts: dict[str, float] = {}
        self._latest_snapshot: RoomSnapshot | None = None
        self._start_time = 0.0
        self._loop_thread: threading.Thread | None = None
        self._replay_sensors: list[CsvReplaySensor] = []

        if sensors is not None:
            self.sensors = list(sensors)
            self.effective_mode = "custom"
        elif replay_csv is not None:
            self._init_replay_sensors(replay_csv, speed=replay_speed, loop=replay_loop)
        else:
            self._init_live_sensors()

        for sensor in self.sensors:
            prof = sensor.profile.with_overrides(
                delta_enter=config.delta_enter,
                std_enter=config.std_enter,
            )
            det = AdaptiveMotionDetector(
                sensor_id=sensor.sensor_id,
                label=sensor.label,
                kind=sensor.kind,
                profile=prof,
            )
            self.fusion.register(det)
            self._last_sample_ts[sensor.sensor_id] = 0.0

        self.logger = SessionLogger(
            log_dir=config.log_dir,
            sensor_ids=[s.sensor_id for s in self.sensors],
            enabled=config.enable_logging and (replay_csv is None),
            max_bytes=config.max_log_bytes,
            mode=self.effective_mode,
        )

    def _init_replay_sensors(self, csv_path: Path, *, speed: float, loop: bool) -> None:
        cols = detect_csv_sensor_columns(csv_path)
        if not cols:
            raise ValueError(f"No `*_rssi` sensor columns found in {csv_path}")
        self.effective_mode = "replay"
        for sid, col, profile in cols:
            rs = CsvReplaySensor(
                csv_path=csv_path,
                sensor_id=sid,
                rssi_column=col,
                stop_event=self.stop_event,
                speed=speed,
                loop=loop,
                profile=profile,
            )
            self.sensors.append(rs)
            self._replay_sensors.append(rs)

    def _init_live_sensors(self) -> None:
        laptop_sensor = LaptopWifiSensor(
            interface=self.config.interface,
            interval_s=self.config.interval_s,
            stop_event=self.stop_event,
            enable_ping=self.config.enable_ping,
            profile=LAPTOP_PROFILE,
            sensor_id="laptop",
        )
        self.sensors.append(laptop_sensor)
        self.lan_ip, _ = detect_lan_ip(laptop_sensor.interface)
        gateway_ip = detect_gateway_ip(laptop_sensor.interface) if self.config.enable_ping else None

        if self.config.mode == "laptop":
            self.effective_mode = "laptop"
            return

        # Resolve ADB targets for `auto` or `hybrid`
        targets: list[tuple[str, str]] = []
        if self.config.adb_targets:
            targets = [(t, "") for t in self.config.adb_targets]
        else:
            discovered = discover_online_adb_targets()
            if discovered:
                targets = discovered if self.config.adb_all else [discovered[0]]
                if len(discovered) > 1 and not self.config.adb_all:
                    self.startup_notes.append(
                        f"Multiple ADB devices found; using {discovered[0][0]}. Pass --adb-all to use all."
                    )

        if not targets:
            if self.config.mode == "hybrid":
                raise RuntimeError(
                    "Hybrid mode requires at least one connected ADB device. "
                    "Connect a phone or pass --adb-target <serial>, or use --mode laptop / --mode auto."
                )
            self.effective_mode = "laptop"
            self.startup_notes.append(
                "No online ADB phone detected; running cleanly in standalone laptop mode."
            )
            return

        self.effective_mode = "hybrid"
        for idx, (serial, model) in enumerate(targets):
            sid = "phone" if len(targets) == 1 else f"phone_{idx + 1}"
            self.sensors.append(
                AndroidAdbSensor(
                    adb_target=serial,
                    interval_s=max(0.25, self.config.interval_s),
                    stop_event=self.stop_event,
                    gateway_ip=gateway_ip,
                    model_hint=model,
                    profile=ANDROID_ADB_PROFILE,
                    sensor_id=sid,
                )
            )

    def start_sensors(self) -> None:
        self._start_time = time.time()
        for sensor in self.sensors:
            sensor.start()

    def start_background_loop(self) -> None:
        """Start sensors and run the fusion tick loop in a background thread (used by Web server)."""
        self.start_sensors()
        self._loop_thread = threading.Thread(target=self._run_loop, name="fusion-loop", daemon=True)
        self._loop_thread.start()

    def _run_loop(self) -> None:
        while not self.stop_event.is_set():
            self.tick()
            if self._replay_sensors and all(r.finished for r in self._replay_sensors):
                break
            self.stop_event.wait(self.config.interval_s)

    def tick(self) -> RoomSnapshot:
        """Sample all active sensors once, update DSP + fusion, log CSV, and notify SSE clients."""
        now = time.time()
        if self._start_time == 0.0:
            self._start_time = now
        elapsed = now - self._start_time
        latest_event: MotionEvent | None = None

        with self._lock:
            for sensor in self.sensors:
                sample, online, err = sensor.read_latest()
                if sample is not None and sample.timestamp != self._last_sample_ts[sensor.sensor_id]:
                    self._last_sample_ts[sensor.sensor_id] = sample.timestamp
                    _, ev = self.fusion.ingest(
                        sensor.sensor_id,
                        sample.rssi,
                        now,
                        elapsed,
                        bssid=sample.bssid,
                        ssid=sample.ssid,
                        freq_mhz=sample.freq_mhz,
                    )
                    if ev is not None:
                        latest_event = ev
                else:
                    self.fusion.mark_health(sensor.sensor_id, now, online=online, error=err)

            snapshot = self.fusion.build_snapshot(elapsed, latest_event=latest_event)
            self._latest_snapshot = snapshot
            payload = snapshot.to_dict()
            self._history.append(payload)
            self.logger.write(snapshot)
            subscribers = list(self._subscribers)

        for sub_q in subscribers:
            if sub_q.full():
                try:
                    sub_q.get_nowait()
                except queue.Empty:
                    pass
            try:
                sub_q.put_nowait(payload)
            except queue.Full:
                pass

        return snapshot

    def recalibrate(self) -> None:
        with self._lock:
            self.fusion.recalibrate_all()

    def update_thresholds(
        self,
        *,
        delta_enter: float | None = None,
        std_enter: float | None = None,
    ) -> dict[str, dict[str, float]]:
        with self._lock:
            return self.fusion.update_thresholds_all(delta_enter=delta_enter, std_enter=std_enter)

    def subscribe(self) -> queue.Queue[dict[str, Any]]:
        sub_q: queue.Queue[dict[str, Any]] = queue.Queue(maxsize=32)
        with self._lock:
            self._subscribers.add(sub_q)
        return sub_q

    def unsubscribe(self, sub_q: queue.Queue[dict[str, Any]]) -> None:
        with self._lock:
            self._subscribers.discard(sub_q)

    def get_status(self) -> dict[str, Any]:
        with self._lock:
            detectors = self.fusion.detectors
            first_prof = detectors[0].profile if detectors else LAPTOP_PROFILE
            return {
                "mode": self.effective_mode,
                "lan_ip": self.lan_ip,
                "port": self.config.port,
                "interval_s": self.config.interval_s,
                "log_file": self.logger.current_path.name if self.logger.current_path else None,
                "notes": list(self.startup_notes),
                "thresholds": {
                    "delta_enter": first_prof.delta_enter,
                    "delta_exit": first_prof.delta_exit,
                    "std_enter": first_prof.std_enter,
                    "std_exit": first_prof.std_exit,
                },
                "latest": self._latest_snapshot.to_dict() if self._latest_snapshot else None,
                "history": list(self._history),
                "events": [e.to_dict() for e in self.fusion.events[-50:]],
            }

    def stop(self) -> None:
        self.stop_event.set()
        for sensor in self.sensors:
            sensor.stop()
        if self._loop_thread and self._loop_thread.is_alive():
            self._loop_thread.join(timeout=2.0)
        self.logger.close()
