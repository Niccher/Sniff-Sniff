"""Cross-platform laptop Wi-Fi RSSI sensor (Linux `iw`, Windows `netsh`, macOS CoreWLAN)."""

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
from sniff_sniff.logging_utils import get_logger
from sniff_sniff.sensors.base import BaseSensor, Sample

GATEWAY_RE = re.compile(r"default via (\d+\.\d+\.\d+\.\d+)")
IPV4_RE = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}$")

# Windows `netsh wlan show interfaces` patterns
WIN_SSID_RE = re.compile(r"^\s*SSID\s*:\s*(.+)$", re.MULTILINE)
WIN_BSSID_RE = re.compile(r"^\s*BSSID\s*:\s*([0-9a-fA-F:]{17})$", re.MULTILINE)
WIN_SIGNAL_RE = re.compile(r"^\s*Signal\s*:\s*(\d+)%", re.MULTILINE)
WIN_CHANNEL_RE = re.compile(r"^\s*Channel\s*:\s*(\d+)", re.MULTILINE)
WIN_RX_RE = re.compile(r"^\s*Receive rate \(Mbps\)\s*:\s*(\d+(?:\.\d+)?)", re.MULTILINE)
WIN_TX_RE = re.compile(r"^\s*Transmit rate \(Mbps\)\s*:\s*(\d+(?:\.\d+)?)", re.MULTILINE)

# macOS `wdutil info` and `system_profiler SPAirPortDataType` patterns
MAC_RSSI_RE = re.compile(r"(?:RSSI|Signal / Noise)\s*:\s*(-?\d+)\s*dBm")
MAC_SSID_RE = re.compile(r"^\s*SSID\s*:\s*(.+)$", re.MULTILINE)
MAC_BSSID_RE = re.compile(r"^\s*BSSID\s*:\s*([0-9a-fA-F:]{17})", re.MULTILINE)
MAC_TX_RE = re.compile(r"(?:Tx Rate|Transmit Rate)\s*:\s*(\d+(?:\.\d+)?)")


def _channel_to_freq_mhz(channel: int) -> int | None:
    """Convert an IEEE 802.11 channel number to approximate center frequency in MHz."""
    if 1 <= channel <= 13:
        return 2407 + channel * 5
    if channel == 14:
        return 2484
    if 36 <= channel <= 177:
        return 5000 + channel * 5
    return None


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


def parse_windows_netsh_interface(output: str, now: float) -> Sample | None:
    """Parse `netsh wlan show interfaces` output into a Sample (Signal % -> dBm)."""
    sig_m = WIN_SIGNAL_RE.search(output)
    if not sig_m:
        return None
    pct = max(0, min(100, int(sig_m.group(1))))
    rssi_dbm = round((pct / 2.0) - 100.0, 1)
    ssid_m = WIN_SSID_RE.search(output)
    bssid_m = WIN_BSSID_RE.search(output)
    ch_m = WIN_CHANNEL_RE.search(output)
    tx_m = WIN_TX_RE.search(output)
    rx_m = WIN_RX_RE.search(output)
    freq = _channel_to_freq_mhz(int(ch_m.group(1))) if ch_m else None
    return Sample(
        rssi=rssi_dbm,
        timestamp=now,
        bssid=bssid_m.group(1).lower() if bssid_m else "",
        ssid=ssid_m.group(1).strip() if ssid_m else "",
        freq_mhz=freq,
        tx_mbps=float(tx_m.group(1)) if tx_m else None,
        rx_mbps=float(rx_m.group(1)) if rx_m else None,
    )


def parse_macos_wifi_info(output: str, now: float) -> Sample | None:
    """Parse macOS `wdutil info` or `system_profiler SPAirPortDataType` output into a Sample."""
    rssi_m = MAC_RSSI_RE.search(output)
    if not rssi_m:
        return None
    ssid_m = MAC_SSID_RE.search(output)
    bssid_m = MAC_BSSID_RE.search(output)
    tx_m = MAC_TX_RE.search(output)
    return Sample(
        rssi=float(rssi_m.group(1)),
        timestamp=now,
        bssid=bssid_m.group(1).lower() if bssid_m else "",
        ssid=ssid_m.group(1).strip() if ssid_m else "",
        tx_mbps=float(tx_m.group(1)) if tx_m else None,
    )


def detect_gateway_ip(interface: str) -> str | None:
    """Find the IPv4 default gateway reachable via `interface` on Linux."""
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
    """Reads live Wi-Fi RSSI from the local Linux, Windows, or macOS wireless adapter."""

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
        self._platform = sys.platform
        if self._platform.startswith("linux"):
            resolved_iface = interface
            if not resolved_iface:
                discovered = discover_wireless_interfaces()
                if not discovered:
                    raise RuntimeError(
                        "No Linux wireless interface found. Specify --interface, use --mode phone, or run `doctor`."
                    )
                resolved_iface = discovered[0]
            self.interface = validate_interface_name(resolved_iface)
        elif self._platform == "win32":
            self.interface = validate_interface_name(interface) if interface else "Wi-Fi"
        elif self._platform == "darwin":
            self.interface = validate_interface_name(interface) if interface else "en0"
        else:
            raise RuntimeError(f"Unsupported platform for local Wi-Fi sensing: {self._platform}")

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
        if self.enable_ping and self._platform.startswith("linux"):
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

    def _poll_linux(self, now: float) -> Sample | None:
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

    def _poll_windows(self, now: float) -> Sample | None:
        netsh = shutil.which("netsh")
        if not netsh:
            return None
        try:
            out = subprocess.check_output(
                [netsh, "wlan", "show", "interfaces"],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=2.0,
            )
            return parse_windows_netsh_interface(out, now)
        except Exception:
            return None

    def _poll_macos(self, now: float) -> Sample | None:
        for cmd in (["wdutil", "info"], ["system_profiler", "SPAirPortDataType"]):
            exe = shutil.which(cmd[0])
            if not exe:
                continue
            try:
                out = subprocess.check_output(
                    [exe, *cmd[1:]], stderr=subprocess.DEVNULL, text=True, timeout=3.0
                )
                sample = parse_macos_wifi_info(out, now)
                if sample is not None:
                    return sample
            except Exception:
                continue
        return None

    def _poll_once(self) -> Sample | None:
        now = time.time()
        if self._platform.startswith("linux"):
            return self._poll_linux(now)
        if self._platform == "win32":
            return self._poll_windows(now)
        if self._platform == "darwin":
            return self._poll_macos(now)
        return None

    def _try_failover_interface(self) -> str | None:
        """On Linux, switch to another connected wireless interface if current NIC drops."""
        if not self._platform.startswith("linux"):
            return None
        for candidate in discover_wireless_interfaces():
            if candidate == self.interface:
                continue
            prev_iface = self.interface
            self.interface = candidate
            sample = self._poll_linux(time.time())
            if sample is not None:
                self.label = f"Laptop ({candidate})"
                get_logger("sensor.laptop").info(
                    "Auto-switched Wi-Fi interface: %s -> %s", prev_iface, candidate
                )
                self._publish_sample(sample)
                return candidate
            self.interface = prev_iface
        return None

    def _run(self) -> None:
        miss_count = 0
        try:
            while not self.stop_event.is_set():
                sample = self._poll_once()
                if sample is not None:
                    miss_count = 0
                    self._publish_sample(sample)
                else:
                    miss_count += 1
                    if miss_count >= 4 and miss_count % 4 == 0:
                        if self._try_failover_interface() is not None:
                            miss_count = 0
                            self.stop_event.wait(self.interval_s)
                            continue
                    self._publish_error(
                        f"Interface {self.interface} disconnected or unreadable",
                        online=False,
                    )
                self.stop_event.wait(self.interval_s)
        finally:
            self.stop()
