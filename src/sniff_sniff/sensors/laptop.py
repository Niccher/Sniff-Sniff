"""Standalone Linux laptop Wi-Fi RSSI sensor (`iw` + `/proc/net/wireless`)."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from sniff_sniff.config import DetectorProfile, LAPTOP_PROFILE, validate_interface_name
from sniff_sniff.doctor import discover_wireless_interfaces, parse_iw_link
from sniff_sniff.sensors.base import BaseSensor, Sample

GATEWAY_RE = re.compile(r"default via (\d+\.\d+\.\d+\.\d+)")
IPV4_RE = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}$")


def parse_proc_net_wireless(content: str, interface: str) -> float | None:
    """Parse `/proc/net/wireless` text for a given wireless interface's signal level in dBm."""
    prefix = f"{interface}:"
    for line in content.splitlines():
        if prefix in line:
            after = line.split(prefix, 1)[1].strip()
            parts = after.split()
            if len(parts) >= 3:
                try:
                    raw_val = float(parts[2].rstrip("."))
                except ValueError:
                    return None
                return raw_val if raw_val < 0 else raw_val - 256.0
    return None


def detect_gateway_ip(interface: str) -> str | None:
    """Find the IPv4 default gateway reachable via `interface`."""
    ip_bin = shutil.which("ip")
    if not ip_bin:
        return None
    try:
        safe_iface = validate_interface_name(interface)
        out = subprocess.check_output(
            [ip_bin, "route", "show", "default", "dev", safe_iface],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=1.5,
        )
        match = GATEWAY_RE.search(out)
        if match and IPV4_RE.match(match.group(1)):
            return match.group(1)
    except Exception:
        return None
    return None


class LaptopWifiSensor(BaseSensor):
    """Reads live Wi-Fi RSSI directly from a local Linux wireless interface."""

    def __init__(
        self,
        interface: str | None,
        interval_s: float,
        stop_event: threading.Event,
        *,
        enable_ping: bool = True,
        profile: DetectorProfile = LAPTOP_PROFILE,
        sensor_id: str = "laptop",
    ) -> None:
        if not sys.platform.startswith("linux"):
            raise RuntimeError(
                "Standalone laptop Wi-Fi sensing requires Linux (`iw` or `/proc/net/wireless`)."
            )

        resolved_iface = interface
        if not resolved_iface:
            discovered = discover_wireless_interfaces()
            if not discovered:
                raise RuntimeError(
                    "No Linux wireless interface found. Specify --interface or run `sniff-sniff doctor`."
                )
            resolved_iface = discovered[0]

        self.interface = validate_interface_name(resolved_iface)
        self.interval_s = max(0.1, interval_s)
        self.enable_ping = enable_ping
        self._iw_bin = shutil.which("iw")
        self._ping_proc: subprocess.Popen[bytes] | None = None
        self._thread = threading.Thread(
            target=self._run,
            name=f"sensor-{sensor_id}",
            daemon=True,
        )

        super().__init__(
            sensor_id=sensor_id,
            label=f"Laptop ({self.interface})",
            kind="laptop",
            profile=profile,
            stop_event=stop_event,
        )

    def start(self) -> None:
        if self.enable_ping:
            gw = detect_gateway_ip(self.interface)
            ping_bin = shutil.which("ping")
            if gw and ping_bin:
                try:
                    self._ping_proc = subprocess.Popen(
                        [ping_bin, "-i", "0.3", gw],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                except Exception:
                    self._ping_proc = None
        self._thread.start()

    def stop(self) -> None:
        if self._ping_proc and self._ping_proc.poll() is None:
            try:
                self._ping_proc.terminate()
                self._ping_proc.wait(timeout=1.5)
            except Exception:
                try:
                    self._ping_proc.kill()
                except Exception:
                    pass

    def _poll_once(self) -> Sample | None:
        now = time.time()
        if self._iw_bin:
            try:
                out = subprocess.check_output(
                    [self._iw_bin, "dev", self.interface, "link"],
                    stderr=subprocess.DEVNULL,
                    text=True,
                    timeout=1.5,
                )
                link = parse_iw_link(self.interface, out)
                if link.connected and link.signal_dbm is not None:
                    tx_m = re.search(r"tx bitrate:\s*(\d+(?:\.\d+)?)\s*MBit/s", out)
                    rx_m = re.search(r"rx bitrate:\s*(\d+(?:\.\d+)?)\s*MBit/s", out)
                    return Sample(
                        rssi=link.signal_dbm,
                        timestamp=now,
                        bssid=link.bssid,
                        ssid=link.ssid,
                        freq_mhz=link.freq_mhz,
                        tx_mbps=float(tx_m.group(1)) if tx_m else None,
                        rx_mbps=float(rx_m.group(1)) if rx_m else None,
                    )
            except Exception:
                pass

        proc_path = Path("/proc/net/wireless")
        if proc_path.is_file():
            try:
                text = proc_path.read_text(encoding="utf-8")
                rssi = parse_proc_net_wireless(text, self.interface)
                if rssi is not None:
                    return Sample(rssi=rssi, timestamp=now)
            except Exception:
                pass

        return None

    def _run(self) -> None:
        try:
            while not self.stop_event.is_set():
                sample = self._poll_once()
                if sample is not None:
                    self._publish_sample(sample)
                else:
                    self._publish_error(
                        f"Interface {self.interface} disconnected or unreadable",
                        online=False,
                    )
                self.stop_event.wait(self.interval_s)
        finally:
            self.stop()
