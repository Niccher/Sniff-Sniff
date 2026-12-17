"""Shared multi-sensor monitoring runtime used by both CLI and Web Dashboard."""

from __future__ import annotations

import queue
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Any

from sniff_sniff.alerts import MotionNotifier
from sniff_sniff.config import ANDROID_ADB_PROFILE, AppConfig, LAPTOP_PROFILE
from sniff_sniff.doctor import detect_lan_ip, discover_wireless_interfaces
from sniff_sniff.dsp.detector import AdaptiveMotionDetector
from sniff_sniff.dsp.fusion import MotionEvent, RoomFusionEngine, RoomSnapshot
from sniff_sniff.logging_utils import get_logger, log_motion
from sniff_sniff.network_info import (
    NetworkCardInfo,
    PhoneHardwareInfo,
    discover_lan_devices,
    inspect_network_card,
    inspect_phone_hardware,
)
from sniff_sniff.sensors.adb_discover import discover_lan_adb_devices
from sniff_sniff.sensors.android_adb import AndroidAdbSensor, discover_online_adb_targets
from sniff_sniff.sensors.ap_watcher import MultiApWatcher
from sniff_sniff.sensors.base import BaseSensor
from sniff_sniff.sensors.esp32_csi import Esp32CsiSensor
from sniff_sniff.sensors.laptop import LaptopWifiSensor, detect_gateway_ip
from sniff_sniff.sensors.replay import CsvReplaySensor, detect_csv_sensor_columns
from sniff_sniff.sensors.scanner import AccessPoint, scan_android_aps, scan_laptop_aps
from sniff_sniff.storage.logger import SessionLogger
from sniff_sniff.versioning import get_build_info


class MonitoringRuntime:
    """Orchestrates sensors, DSP detectors, hardware inventory, logging, and SSE subscribers."""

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
        self.fusion = RoomFusionEngine(max_events=200, occupancy_hold_s=config.occupancy_hold_s)
        self.sensors: list[BaseSensor] = []
        self.effective_mode: str = config.mode
        self.startup_notes: list[str] = []
        self.lan_ip: str | None = None
        self.active_interface: str | None = config.interface
        self.network_card: NetworkCardInfo = NetworkCardInfo()
        self.phone_hardware: dict[str, PhoneHardwareInfo] = {}
        self.sensor_stickers: dict[str, list[dict[str, str]]] = {}

        self._lock = threading.Lock()
        self._history: deque[dict[str, Any]] = deque(maxlen=300)
        self._markers: deque[dict[str, Any]] = deque(maxlen=100)
        self._subscribers: set[queue.Queue[dict[str, Any]]] = set()
        self._last_sample_ts: dict[str, float] = {}
        self._latest_snapshot: RoomSnapshot | None = None
        self._start_time = 0.0
        self._started_at_str = datetime.now().strftime("%H:%M:%S")
        self._loop_thread: threading.Thread | None = None
        self._replay_sensors: list[CsvReplaySensor] = []
        self._cached_lan_devices: list[dict[str, Any]] = []
        self._cached_aps: list[dict[str, Any]] = []
        self._adb_targets_used: list[str] = []
        self._peak_lan_hosts = 0
        self._peak_nearby_aps = 0
        self._adb_devices_seen: dict[str, str] = {}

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
        self.notifier = MotionNotifier(
            desktop_enabled=config.notify_desktop,
            webhook_url=config.webhook_url,
            cooldown_s=config.alert_cooldown_s,
        )
        self.ap_watcher = MultiApWatcher(
            scan_fn=self._raw_ap_scan,
            on_update=self._on_watchlist_update,
            stop_event=self.stop_event,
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
            self.sensor_stickers[sid] = [
                {
                    "text": "CSV Replay",
                    "icon": "bi-play-circle",
                    "variant": "info",
                    "tooltip": f"Replaying recorded trace from {csv_path.name}",
                }
            ]

    def _resolve_adb_targets(self) -> list[tuple[str, str]]:
        if self.config.adb_targets:
            return [(t, "") for t in self.config.adb_targets]
        res = discover_lan_adb_devices(
            interface=self.active_interface,
            ports=self.config.adb_ports,
            active_probe=self.config.adb_discover,
            skip_if_already_online=True,
        )
        if res.newly_connected:
            self.startup_notes.append(
                f"Auto-discovered and connected ADB phone(s) on {res.probed_subnet or 'LAN'}: {', '.join(res.newly_connected)}"
            )
        discovered = res.online_devices
        if not discovered:
            return []
        if len(discovered) > 1 and not self.config.adb_all:
            self.startup_notes.append(
                f"Multiple ADB devices found; using {discovered[0][0]}. Pass --adb-all to attach all."
            )
            return [discovered[0]]
        return discovered

    def attach_phone_target(
        self,
        serial: str,
        model: str = "",
        *,
        start_immediately: bool = True,
    ) -> dict[str, Any] | None:
        """Hot-attach an Android ADB phone into a running MonitoringRuntime without restarting."""
        with self._lock:
            if serial in self._adb_targets_used:
                return None
            existing_phone_ids = [s.sensor_id for s in self.sensors if s.sensor_id.startswith("phone")]
            sid = "phone" if not existing_phone_ids else f"phone_{len(existing_phone_ids) + 1}"
            self._adb_targets_used.append(serial)

        gateway_ip = (
            (self.network_card.gateway_ip or detect_gateway_ip(self.active_interface))
            if (self.config.enable_ping and self.active_interface)
            else None
        )
        hw = inspect_phone_hardware(serial)
        if not hw.model and model:
            hw.model = model

        sensor = AndroidAdbSensor(
            adb_target=serial,
            interval_s=max(0.25, self.config.interval_s),
            stop_event=self.stop_event,
            gateway_ip=gateway_ip,
            model_hint=hw.model or model,
            profile=ANDROID_ADB_PROFILE,
            sensor_id=sid,
        )
        prof = sensor.profile.with_overrides(
            delta_enter=self.config.delta_enter,
            std_enter=self.config.std_enter,
        )
        det = AdaptiveMotionDetector(
            sensor_id=sensor.sensor_id,
            label=sensor.label,
            kind=sensor.kind,
            profile=prof,
        )

        with self._lock:
            self.phone_hardware[sid] = hw
            self.sensor_stickers[sid] = [s.to_dict() for s in hw.stickers]
            self.sensors.append(sensor)
            self.fusion.register(det)
            self._last_sample_ts[sid] = 0.0
            if self.effective_mode == "laptop":
                self.effective_mode = "hybrid"
            self.logger.update_sensors([s.sensor_id for s in self.sensors])
            subscribers = list(self._subscribers)
            topo_payload = {
                "mode": self.effective_mode,
                "sensor_stickers": dict(self.sensor_stickers),
                "phones": {k: v.to_dict() for k, v in self.phone_hardware.items()},
                "attached_sensor_id": sid,
                "attached_label": sensor.label,
            }

        if start_immediately:
            sensor.start()

        self._broadcast({"_event": "topology", "data": topo_payload}, subscribers)
        get_logger("runtime").info("Hot-attached %s (%s) -> mode=%s", sensor.label, serial, self.effective_mode)
        return {
            "sensor_id": sid,
            "serial": serial,
            "label": sensor.label,
            "model": hw.model or model,
        }

    def discover_and_attach_phones(self, *, active_probe: bool = True) -> dict[str, Any]:
        """Scan LAN for ADB phones and hot-attach any newly found device(s) live."""
        res = discover_lan_adb_devices(
            interface=self.active_interface,
            ports=self.config.adb_ports,
            active_probe=active_probe,
            skip_if_already_online=False,
        )
        attached: list[dict[str, Any]] = []
        for serial, model in res.online_devices:
            if not self.config.adb_all and self._adb_targets_used:
                break
            info = self.attach_phone_target(serial, model, start_immediately=True)
            if info is not None:
                attached.append(info)

        return {
            "probed_subnet": res.probed_subnet,
            "newly_connected": list(res.newly_connected),
            "attached": attached,
            "mode": self.effective_mode,
            "adb_devices": [
                {"serial": s, "model": m, "transport": "tcp" if ":" in s else "usb"}
                for s, m in res.online_devices
            ],
        }

    def _init_live_sensors(self) -> None:
        # Inspect local Wi-Fi card for hardware stickers & LAN dashboard hints
        if not self.active_interface:
            ifaces = discover_wireless_interfaces()
            self.active_interface = ifaces[0] if ifaces else None

        self.network_card = inspect_network_card(self.active_interface)
        self.lan_ip = self.network_card.ipv4 or detect_lan_ip(self.active_interface)[0]
        gateway_ip = (
            (self.network_card.gateway_ip or detect_gateway_ip(self.active_interface))
            if (self.config.enable_ping and self.active_interface)
            else None
        )

        # Standalone phone-only mode skips the laptop Wi-Fi receiver
        if self.config.mode != "phone":
            try:
                laptop_sensor = LaptopWifiSensor(
                    interface=self.active_interface,
                    interval_s=self.config.interval_s,
                    stop_event=self.stop_event,
                    enable_ping=self.config.enable_ping,
                    profile=LAPTOP_PROFILE,
                    sensor_id="laptop",
                )
                self.active_interface = laptop_sensor.interface
                self.sensors.append(laptop_sensor)
                self.sensor_stickers["laptop"] = [s.to_dict() for s in self.network_card.stickers]
            except RuntimeError as exc:
                if self.config.mode == "laptop":
                    raise
                self.startup_notes.append(f"Laptop Wi-Fi unavailable ({exc}); checking for ADB phones / standby.")

        if self.config.esp32_udp_port or self.config.esp32_serial:
            esp_sensor = Esp32CsiSensor(
                self.stop_event,
                udp_port=self.config.esp32_udp_port,
                serial_device=self.config.esp32_serial,
            )
            self.sensors.append(esp_sensor)
            transport = f"UDP:{self.config.esp32_udp_port}" if self.config.esp32_udp_port else str(self.config.esp32_serial)
            self.sensor_stickers[esp_sensor.sensor_id] = [
                {
                    "text": "ESP32-S3 CSI",
                    "icon": "bi-cpu-fill",
                    "variant": "success",
                    "tooltip": f"Live ESP32-S3 raw OFDM Channel State Information stream ({transport})",
                },
                {
                    "text": "52+ Subcarriers",
                    "icon": "bi-soundwave",
                    "variant": "info",
                    "tooltip": "Computes per-subcarrier I/Q amplitudes at 50-100 Hz for high-sensitivity Wi-Fi vision",
                },
            ]
            from sniff_sniff.network_info import SensingVerdict

            self.network_card.csi_capable = True
            self.network_card.verdict = SensingVerdict(
                tier="csi_ready",
                compatible_for_rssi=True,
                compatible_for_csi=True,
                badge_text="CSI & RSSI Ready (ESP32-S3)",
                headline=f"ESP32-S3 CSI receiver active ({transport}) — full subcarrier Wi-Fi sensing enabled",
                message="Receiving raw Channel State Information (I/Q subcarrier amplitudes) alongside local RSSI receivers.",
                upgrade_hint="Open the 2D Room Activity Grid to visualize live RF Fresnel zones across your room.",
                alert_variant="success",
            )

        if self.config.mode == "laptop":
            self.effective_mode = "hybrid" if len(self.sensors) > 1 else "laptop"
            return

        targets = self._resolve_adb_targets()
        if not targets:
            if self.config.mode in ("hybrid", "phone"):
                raise RuntimeError(
                    f"{self.config.mode.capitalize()} mode requires at least one connected ADB device. "
                    "Connect a phone or pass --adb-target <serial>, or use --mode laptop / --mode auto."
                )
            if self.sensors:
                self.effective_mode = "laptop"
                self.startup_notes.append(
                    "No online ADB phone detected; running cleanly in standalone laptop mode."
                )
            else:
                self.effective_mode = "standby"
                self.startup_notes.append(
                    "No local Wi-Fi adapter or ADB phone detected yet; running in standby mode. "
                    "Use Phone Access -> Scan LAN & Attach Phone or replay saved CSV logs."
                )
            return

        self.effective_mode = "phone" if (self.config.mode == "phone" or not self.sensors) else "hybrid"
        for idx, (serial, model) in enumerate(targets):
            sid = "phone" if len(targets) == 1 else f"phone_{idx + 1}"
            self._adb_targets_used.append(serial)
            hw = inspect_phone_hardware(serial)
            if not hw.model and model:
                hw.model = model
            self.phone_hardware[sid] = hw
            self.sensor_stickers[sid] = [s.to_dict() for s in hw.stickers]
            self.sensors.append(
                AndroidAdbSensor(
                    adb_target=serial,
                    interval_s=max(0.25, self.config.interval_s),
                    stop_event=self.stop_event,
                    gateway_ip=gateway_ip,
                    model_hint=hw.model or model,
                    profile=ANDROID_ADB_PROFILE,
                    sensor_id=sid,
                )
            )

    def start_sensors(self) -> None:
        self._start_time = time.time()
        for sensor in self.sensors:
            sensor.start()

    def start_background_loop(self) -> None:
        """Start sensors, AP watcher, and the fusion tick loop in background threads."""
        self.start_sensors()
        self.ap_watcher.start()
        self._loop_thread = threading.Thread(target=self._run_loop, name="fusion-loop", daemon=True)
        self._loop_thread.start()

    def _run_loop(self) -> None:
        while not self.stop_event.is_set():
            self.tick()
            if self._replay_sensors and all(r.finished for r in self._replay_sensors):
                break
            self.stop_event.wait(self.config.interval_s)

    def _broadcast(self, payload: dict[str, Any], subscribers: list[queue.Queue[dict[str, Any]]]) -> None:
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
                        tx_mbps=sample.tx_mbps,
                        rx_mbps=sample.rx_mbps,
                        tx_retries=sample.tx_retries,
                    )
                    if ev is not None:
                        latest_event = ev
                        if ev.kind == "MOTION_START":
                            log_motion(get_logger("fusion"), ev.message)
                            self.notifier.notify(ev, now=now)
                        elif ev.kind == "BSSID_ROAM":
                            get_logger("fusion").warning("%s", ev.message)
                        else:
                            get_logger("fusion").info("%s", ev.message)
                else:
                    self.fusion.mark_health(sensor.sensor_id, now, online=online, error=err)

            snapshot = self.fusion.build_snapshot(elapsed, latest_event=latest_event)
            self._latest_snapshot = snapshot
            payload = snapshot.to_dict()
            payload["kpis"] = self._compute_kpis_locked(elapsed)
            self._history.append(payload)
            self.logger.write(snapshot)
            subscribers = list(self._subscribers)

        self._broadcast({"_event": "tick", "data": payload}, subscribers)
        return snapshot

    def _compute_kpis_locked(self, elapsed_s: float) -> dict[str, Any]:
        detectors = self.fusion.detectors
        total_triggers = sum(d.snapshot.motion_count for d in detectors)
        total_samples = sum(d.snapshot.samples_seen for d in detectors)
        motion_samples = sum(d.snapshot.motion_samples for d in detectors)
        active_pct = round((motion_samples / total_samples) * 100.0, 1) if total_samples > 0 else 0.0
        peak_delta = round(max((d.snapshot.max_delta for d in detectors), default=0.0), 1)
        avgs = [d.snapshot.avg_rssi for d in detectors if d.snapshot.avg_rssi is not None]
        avg_floor = round(sum(avgs) / len(avgs), 1) if avgs else None
        return {
            "uptime_s": round(elapsed_s, 1),
            "total_motion_events": total_triggers,
            "active_time_pct": active_pct,
            "peak_delta_db": peak_delta,
            "avg_signal_dbm": avg_floor,
        }

    def add_marker(self, note: str) -> dict[str, Any]:
        """Insert a user experiment marker onto the live chart and event log."""
        now = time.time()
        elapsed = 0.0 if self._start_time == 0.0 else (now - self._start_time)
        with self._lock:
            ev = self.fusion.record_marker(note, elapsed)
            marker = {
                "timestamp": ev.timestamp,
                "elapsed_s": round(elapsed, 2),
                "note": note.strip() or "Experiment marker",
                "event": ev.to_dict(),
            }
            self._markers.append(marker)
            subscribers = list(self._subscribers)
        self._broadcast({"_event": "marker", "data": marker}, subscribers)
        return marker

    def recalibrate(self) -> None:
        with self._lock:
            self.fusion.recalibrate_all()

    def update_thresholds(
        self,
        *,
        delta_enter: float | None = None,
        std_enter: float | None = None,
        occupancy_hold_s: float | None = None,
    ) -> dict[str, dict[str, float]]:
        with self._lock:
            if occupancy_hold_s is not None:
                self.config.occupancy_hold_s = self.fusion.set_occupancy_hold(occupancy_hold_s)
            return self.fusion.update_thresholds_all(delta_enter=delta_enter, std_enter=std_enter)

    def refresh_network_inventory(self, *, active_sweep: bool = False) -> dict[str, Any]:
        """Refresh local NIC metrics, phone hardware specs, and LAN neighbor table."""
        card = inspect_network_card(self.active_interface)
        phone_ips = {
            hw.ip_address for hw in self.phone_hardware.values() if hw.ip_address
        }
        devices = discover_lan_devices(
            self.active_interface,
            active_sweep=active_sweep,
            phone_ips=phone_ips,
        )
        lan_dicts = [d.to_dict() for d in devices]
        adb_online = discover_online_adb_targets()
        with self._lock:
            self.network_card = card
            if "laptop" in self.sensor_stickers:
                self.sensor_stickers["laptop"] = [s.to_dict() for s in card.stickers]
            self._cached_lan_devices = lan_dicts
            self._peak_lan_hosts = max(self._peak_lan_hosts, len(lan_dicts))
            for s, m in adb_online:
                self._adb_devices_seen[s] = m
            phones = {sid: hw.to_dict() for sid, hw in self.phone_hardware.items()}
        return {
            "network_card": card.to_dict(),
            "phones": phones,
            "adb_devices": [
                {"serial": s, "model": m, "transport": "tcp" if ":" in s else "usb"}
                for s, m in adb_online
            ],
            "lan_devices": lan_dicts,
        }

    def _raw_ap_scan(self) -> list[AccessPoint]:
        aps: list[AccessPoint] = []
        if self.effective_mode != "replay":
            aps.extend(scan_laptop_aps(self.active_interface, rescan=True))
            for serial in list(self._adb_targets_used):
                aps.extend(scan_android_aps(serial, trigger_scan=True))
        return aps

    def _on_watchlist_update(self, items: list[dict[str, Any]]) -> None:
        with self._lock:
            subscribers = list(self._subscribers)
        self._broadcast({"_event": "watchlist", "data": items}, subscribers)

    def scan_nearby_aps(self) -> list[dict[str, Any]]:
        """Trigger an on-demand nearby Wi-Fi AP scan from laptop and/or connected phone."""
        aps = self._raw_ap_scan()
        if self.ap_watcher.list_items():
            self.ap_watcher.ingest_scan(aps)
        # Deduplicate by (source, bssid) and annotate co-channel overlap with current frequency
        active_freq = self.network_card.freq_mhz
        rows: list[dict[str, Any]] = []
        seen: set[tuple[str, str]] = set()
        for ap in sorted(aps, key=lambda item: item.rssi_dbm, reverse=True):
            key = (ap.source, ap.bssid)
            if key in seen:
                continue
            seen.add(key)
            rows.append(
                {
                    "source": ap.source,
                    "bssid": ap.bssid,
                    "ssid": ap.ssid,
                    "freq_mhz": ap.freq_mhz,
                    "rssi_dbm": ap.rssi_dbm,
                    "security": ap.security,
                    "co_channel": bool(active_freq and ap.freq_mhz == active_freq),
                }
            )
        with self._lock:
            self._cached_aps = rows[:40]
            self._peak_nearby_aps = max(self._peak_nearby_aps, len(self._cached_aps))
            return list(self._cached_aps)

    def subscribe(self) -> queue.Queue[dict[str, Any]]:
        sub_q: queue.Queue[dict[str, Any]] = queue.Queue(maxsize=40)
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
            elapsed = 0.0 if self._start_time == 0.0 else (time.time() - self._start_time)
            return {
                "build": get_build_info().to_dict(),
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
                    "occupancy_hold_s": self.fusion.occupancy_hold_s,
                },
                "kpis": self._compute_kpis_locked(elapsed),
                "sensor_stickers": dict(self.sensor_stickers),
                "network_card": self.network_card.to_dict(),
                "phones": {sid: hw.to_dict() for sid, hw in self.phone_hardware.items()},
                "latest": self._latest_snapshot.to_dict() if self._latest_snapshot else None,
                "history": list(self._history),
                "markers": list(self._markers),
                "events": [e.to_dict() for e in self.fusion.events[-60:]],
                "lan_devices": list(self._cached_lan_devices),
                "nearby_aps": list(self._cached_aps),
                "watchlist": self.ap_watcher.list_items(),
            }

    def build_session_summary(self, *, endpoint_label: str = "") -> dict[str, Any]:
        """Collect complete runtime, motion, discovered-instance, and file metrics for shutdown output."""
        now = time.time()
        elapsed = 0.0 if self._start_time == 0.0 else max(0.0, now - self._start_time)
        build = get_build_info()
        with self._lock:
            kpis = self._compute_kpis_locked(elapsed)
            sensors_summary = [
                {
                    "sensor_id": det.sensor_id,
                    "label": det.snapshot.label,
                    "samples_seen": det.snapshot.samples_seen,
                    "motion_count": det.snapshot.motion_count,
                    "recalibrated_count": det.snapshot.recalibrated_count,
                    "avg_rssi": det.snapshot.avg_rssi,
                }
                for det in self.fusion.detectors
            ]
            adb_seen = dict(self._adb_devices_seen)
            for serial in self._adb_targets_used:
                adb_seen.setdefault(serial, "")
            lan_count = max(self._peak_lan_hosts, len(self._cached_lan_devices))
            ap_count = max(self._peak_nearby_aps, len(self._cached_aps))
            watched_count = len(self.ap_watcher.list_items())
            markers_count = len(self._markers)
            subnet_cidr = self.network_card.subnet_cidr

        csv_path = self.logger.current_path
        csv_bytes = csv_path.stat().st_size if (csv_path and csv_path.is_file()) else 0
        app_log_name = "sniff_app.jsonl" if self.config.log_json else "sniff_app.log"
        app_log_candidate = self.config.log_dir / app_log_name
        app_log_path = str(app_log_candidate) if (self.config.enable_logging and app_log_candidate.is_file()) else None

        return {
            "version": build.version,
            "commit_hash": build.commit_hash,
            "mode": self.effective_mode,
            "endpoint_label": endpoint_label,
            "started_at": self._started_at_str,
            "ended_at": datetime.now().strftime("%H:%M:%S"),
            "duration_s": round(elapsed, 1),
            "kpis": kpis,
            "markers_count": markers_count,
            "sensors": sensors_summary,
            "adb_devices": [
                {
                    "serial": serial,
                    "model": model.replace("_", " ") if model else "",
                    "transport": "TCP" if ":" in serial else "USB",
                }
                for serial, model in sorted(adb_seen.items())
            ],
            "lan_hosts_count": lan_count,
            "subnet_cidr": subnet_cidr,
            "nearby_aps_count": ap_count,
            "watched_aps_count": watched_count,
            "csv_log_path": str(csv_path) if csv_path else None,
            "csv_log_bytes": csv_bytes,
            "app_log_path": app_log_path,
        }

    def stop(self) -> None:
        self.stop_event.set()
        for sensor in self.sensors:
            sensor.stop()
        if self._loop_thread and self._loop_thread.is_alive():
            self._loop_thread.join(timeout=2.0)
        self.logger.close()
