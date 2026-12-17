"""Android phone Wi-Fi RSSI sensor using a persistent `adb shell` stream."""

from __future__ import annotations

import re
import shutil
import subprocess
import threading
import time

from sniff_sniff.config import ANDROID_ADB_PROFILE, DetectorProfile, validate_adb_target
from sniff_sniff.doctor import parse_adb_devices_output
from sniff_sniff.sensors.base import BaseSensor, Sample
from sniff_sniff.sensors.laptop import IPV4_RE

ADB_RSSI_RE = re.compile(r"RSSI:\s*(-?\d+)")
ADB_SSID_RE = re.compile(r'SSID:\s*"([^"]*)"')
ADB_BSSID_RE = re.compile(r"BSSID:\s*([0-9a-fA-F:]{17})")
ADB_FREQ_RE = re.compile(r"Frequency:\s*(\d+)\s*MHz")
ADB_TX_SPEED_RE = re.compile(r"Tx Link speed:\s*(\d+(?:\.\d+)?)Mbps")
ADB_RX_SPEED_RE = re.compile(r"Rx Link speed:\s*(\d+(?:\.\d+)?)Mbps")


def parse_adb_wifi_status_line(line: str, now: float) -> Sample | None:
    """Parse a `WifiInfo: ...` line emitted by `adb shell cmd wifi status`."""
    rssi_m = ADB_RSSI_RE.search(line)
    if not rssi_m:
        return None
    ssid_m = ADB_SSID_RE.search(line)
    bssid_m = ADB_BSSID_RE.search(line)
    freq_m = ADB_FREQ_RE.search(line)
    tx_m = ADB_TX_SPEED_RE.search(line)
    rx_m = ADB_RX_SPEED_RE.search(line)
    return Sample(
        rssi=float(rssi_m.group(1)),
        timestamp=now,
        bssid=bssid_m.group(1).lower() if bssid_m else "",
        ssid=ssid_m.group(1) if ssid_m else "",
        freq_mhz=int(freq_m.group(1)) if freq_m else None,
        tx_mbps=float(tx_m.group(1)) if tx_m else None,
        rx_mbps=float(rx_m.group(1)) if rx_m else None,
    )


def discover_online_adb_targets() -> list[tuple[str, str]]:
    """Return a list of (serial, model) for all online ADB devices."""
    adb_bin = shutil.which("adb")
    if not adb_bin:
        return []
    try:
        out = subprocess.check_output(
            [adb_bin, "devices", "-l"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=3.0,
        )
        return [(d.serial, d.model) for d in parse_adb_devices_output(out) if d.state == "device"]
    except Exception:
        return []


class AndroidAdbSensor(BaseSensor):
    """Streams live Android Wi-Fi RSSI via a single persistent `adb shell` process."""

    def __init__(
        self,
        adb_target: str,
        interval_s: float,
        stop_event: threading.Event,
        *,
        gateway_ip: str | None = None,
        model_hint: str = "",
        profile: DetectorProfile = ANDROID_ADB_PROFILE,
        sensor_id: str = "phone",
    ) -> None:
        self.adb_target = validate_adb_target(adb_target)
        self.interval_s = max(0.2, interval_s)
        self.gateway_ip = gateway_ip if (gateway_ip and IPV4_RE.match(gateway_ip)) else None
        self._adb_bin = shutil.which("adb")
        self._proc: subprocess.Popen[str] | None = None
        self._thread = threading.Thread(
            target=self._run,
            name=f"sensor-{sensor_id}",
            daemon=True,
        )

        short_label = model_hint.replace("_", " ") if model_hint else self.adb_target
        super().__init__(
            sensor_id=sensor_id,
            label=f"Phone ({short_label})",
            kind="android_adb",
            profile=profile,
            stop_event=stop_event,
        )

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        proc = self._proc
        if proc and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=1.5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass

    def _build_remote_cmd(self) -> str:
        ping_setup = ""
        ping_cleanup = ""
        if self.gateway_ip:
            ping_setup = f"ping -i 0.5 {self.gateway_ip} >/dev/null 2>&1 & PING_PID=$!; "
            ping_cleanup = 'trap "kill $PING_PID 2>/dev/null" EXIT INT TERM; '
        return (
            f"{ping_setup}{ping_cleanup}"
            f"while true; do cmd wifi status | grep -m1 'RSSI:'; sleep {self.interval_s:.2f}; done"
        )

    def _run(self) -> None:
        if not self._adb_bin:
            self._publish_error("`adb` binary not found in PATH", online=False)
            return

        backoff_s = 2.0
        remote_cmd = self._build_remote_cmd()

        while not self.stop_event.is_set():
            got_data = False
            try:
                self._proc = subprocess.Popen(
                    [self._adb_bin, "-s", self.adb_target, "shell", remote_cmd],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    bufsize=1,
                )
                assert self._proc.stdout is not None
                for line in self._proc.stdout:
                    if self.stop_event.is_set():
                        break
                    sample = parse_adb_wifi_status_line(line, time.time())
                    if sample is not None:
                        got_data = True
                        backoff_s = 2.0
                        self._publish_sample(sample)
                if not self.stop_event.is_set():
                    self._publish_error(
                        f"ADB stream disconnected ({self.adb_target}); retrying in {backoff_s:.0f}s",
                        online=False,
                    )
            except Exception as exc:
                self._publish_error(f"ADB error ({self.adb_target}): {exc}", online=False)
            finally:
                self.stop()

            if not self.stop_event.is_set():
                self.stop_event.wait(backoff_s)
                if not got_data:
                    backoff_s = min(15.0, backoff_s * 2.0)
