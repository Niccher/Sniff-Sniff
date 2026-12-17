"""Plug-and-play ESP32-S3 CSI sensor plugin (UDP or Linux serial, zero pyserial dependency)."""

from __future__ import annotations

import json
import math
import os
import re
import socket
import statistics
import threading
import time
from dataclasses import dataclass

from sniff_sniff.config import DetectorProfile, LAPTOP_PROFILE
from sniff_sniff.logging_utils import get_logger
from sniff_sniff.sensors.base import BaseSensor, Sample

CSI_BRACKET_RE = re.compile(r"\[([^\]]+)\]")
MAC_RE = re.compile(r"[0-9a-fA-F]{2}(?::[0-9a-fA-F]{2}){5}")

ESP32_CSI_PROFILE = DetectorProfile(
    baseline_window=40,
    jitter_window=8,
    warmup_samples=10,
    delta_enter=2.0,
    delta_exit=1.2,
    std_enter=1.0,
    std_exit=0.6,
    exit_cooldown_s=1.0,
    settle_std=0.4,
    settle_seconds=4.0,
    stale_after_s=5.0,
)


@dataclass(frozen=True)
class Esp32CsiFrame:
    """Parsed ESP32 / ESP32-S3 Channel State Information packet."""

    mac: str
    rssi_dbm: float
    channel: int | None
    subcarrier_count: int
    mean_amplitude: float
    amplitude_std: float
    amplitudes: tuple[float, ...]
    timestamp: float


def compute_iq_amplitudes(raw_iq: list[int]) -> list[float]:
    """Convert interleaved `[imag0, real0, imag1, real1, ...]` integers to subcarrier magnitudes."""
    amps: list[float] = []
    pair_count = len(raw_iq) // 2
    for idx in range(pair_count):
        imag = float(raw_iq[idx * 2])
        real = float(raw_iq[idx * 2 + 1])
        amps.append(round(math.hypot(real, imag), 2))
    return amps


def parse_esp32_csi_line(line: str, now: float) -> Esp32CsiFrame | None:
    """
    Parse one ESP32-S3 CSI telemetry line in either:
      1. Standard Espressif `esp-csi` CSV format (`CSI_DATA,seq,mac,rssi,...,[i0,q0,...]`)
      2. Compact JSON UDP packet (`{"mac":"...","rssi":-45,"channel":7,"csi":[i0,q0,...]}`)
    """
    stripped = line.strip()
    if not stripped:
        return None

    # Format 2: JSON UDP payload
    if stripped.startswith("{"):
        try:
            obj = json.loads(stripped)
            rssi = float(obj["rssi"])
            raw_csi = [int(v) for v in obj.get("csi", [])]
            amps = compute_iq_amplitudes(raw_csi)
            mean_amp = statistics.fmean(amps) if amps else 0.0
            amp_std = statistics.pstdev(amps) if len(amps) > 1 else 0.0
            ch = int(obj["channel"]) if obj.get("channel") is not None else None
            return Esp32CsiFrame(
                mac=str(obj.get("mac", "")).lower(),
                rssi_dbm=rssi,
                channel=ch,
                subcarrier_count=len(amps),
                mean_amplitude=round(mean_amp, 2),
                amplitude_std=round(amp_std, 2),
                amplitudes=tuple(amps),
                timestamp=now,
            )
        except Exception:
            return None

    # Format 1: Standard Espressif CSI_DATA CSV
    if not stripped.startswith("CSI_DATA,"):
        return None

    bracket_m = CSI_BRACKET_RE.search(stripped)
    raw_iq: list[int] = []
    if bracket_m:
        tokens = re.split(r"[\s,]+", bracket_m.group(1).strip())
        for tok in tokens:
            if not tok:
                continue
            try:
                raw_iq.append(int(tok))
            except ValueError:
                pass

    prefix = stripped[: bracket_m.start()] if bracket_m else stripped
    cols = [c.strip().strip('"') for c in prefix.split(",")]
    if len(cols) < 4:
        return None

    mac_m = MAC_RE.search(cols[2])
    mac = mac_m.group(0).lower() if mac_m else cols[2].lower()
    try:
        rssi = float(cols[3])
    except ValueError:
        return None

    channel: int | None = None
    if len(cols) > 16:
        try:
            channel = int(cols[16])
        except ValueError:
            channel = None

    amps = compute_iq_amplitudes(raw_iq)
    mean_amp = statistics.fmean(amps) if amps else 0.0
    amp_std = statistics.pstdev(amps) if len(amps) > 1 else 0.0

    return Esp32CsiFrame(
        mac=mac,
        rssi_dbm=rssi,
        channel=channel,
        subcarrier_count=len(amps),
        mean_amplitude=round(mean_amp, 2),
        amplitude_std=round(amp_std, 2),
        amplitudes=tuple(amps),
        timestamp=now,
    )


class Esp32CsiSensor(BaseSensor):
    """Receives live ESP32-S3 CSI frames over UDP or Linux serial (no external dependencies)."""

    def __init__(
        self,
        stop_event: threading.Event,
        *,
        udp_port: int | None = None,
        serial_device: str | None = None,
        profile: DetectorProfile = ESP32_CSI_PROFILE,
        sensor_id: str = "esp32_csi",
    ) -> None:
        if udp_port is None and not serial_device:
            raise ValueError("Esp32CsiSensor requires either udp_port or serial_device")
        self.udp_port = udp_port
        self.serial_device = serial_device
        self._sock: socket.socket | None = None
        self._latest_frame: Esp32CsiFrame | None = None
        self._thread = threading.Thread(target=self._run, name=f"sensor-{sensor_id}", daemon=True)
        transport_label = f"UDP:{udp_port}" if udp_port else str(serial_device)

        super().__init__(
            sensor_id=sensor_id,
            label=f"ESP32-S3 CSI ({transport_label})",
            kind="esp32_csi",
            profile=profile or LAPTOP_PROFILE,
            stop_event=stop_event,
        )

    @property
    def latest_frame(self) -> Esp32CsiFrame | None:
        with self._lock:
            return self._latest_frame

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        if self._sock:
            try:
                self._sock.close()
            except Exception:
                pass
            self._sock = None

    def _ingest_line(self, line: str) -> None:
        frame = parse_esp32_csi_line(line, time.time())
        if frame is None:
            return
        with self._lock:
            self._latest_frame = frame
        freq = (2407 + frame.channel * 5) if (frame.channel and 1 <= frame.channel <= 13) else None
        self._publish_sample(
            Sample(
                rssi=frame.rssi_dbm,
                timestamp=frame.timestamp,
                bssid=frame.mac,
                ssid="ESP32-S3 CSI",
                freq_mhz=freq,
            )
        )

    def _run_udp(self, port: int) -> None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.settimeout(0.5)
        sock.bind(("0.0.0.0", port))
        self._sock = sock
        get_logger("sensor.esp32").info("Listening for ESP32-S3 CSI UDP packets on 0.0.0.0:%d", port)
        try:
            while not self.stop_event.is_set():
                try:
                    data, _addr = sock.recvfrom(4096)
                except TimeoutError:
                    continue
                except OSError:
                    break
                for line in data.decode("utf-8", errors="ignore").splitlines():
                    self._ingest_line(line)
        finally:
            self.stop()

    def _run_serial(self, device: str) -> None:
        log = get_logger("sensor.esp32")
        while not self.stop_event.is_set():
            if not os.path.exists(device):
                self._publish_error(f"Waiting for serial device {device}", online=False)
                self.stop_event.wait(2.0)
                continue
            try:
                # Configure 115200 8N1 via stdlib termios on Linux/macOS (zero pyserial needed)
                import termios

                fd = os.open(device, os.O_RDONLY | os.O_NOCTTY)
                try:
                    attrs = termios.tcgetattr(fd)
                    attrs[4] = termios.B115200
                    attrs[5] = termios.B115200
                    termios.tcsetattr(fd, termios.TCSANOW, attrs)
                except Exception:
                    pass

                log.info("Reading ESP32-S3 CSI serial stream from %s", device)
                with os.fdopen(fd, "r", encoding="utf-8", errors="ignore") as fh:
                    for line in fh:
                        if self.stop_event.is_set():
                            break
                        self._ingest_line(line)
            except Exception as exc:
                self._publish_error(f"Serial read error on {device}: {exc}", online=False)
                self.stop_event.wait(2.0)

    def _run(self) -> None:
        if self.udp_port is not None:
            self._run_udp(self.udp_port)
        elif self.serial_device:
            self._run_serial(self.serial_device)
