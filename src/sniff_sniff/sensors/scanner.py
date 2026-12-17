"""Nearby Wi-Fi access point scanner for both Linux laptops and Android ADB devices."""

from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass

from sniff_sniff.config import validate_adb_target, validate_interface_name

ADB_SCAN_LINE_RE = re.compile(
    r"^\s*([0-9a-fA-F:]{17})\s+(\d+)\s+(-?\d+)\s+(\S+)\s*(.*?)\s*(\[.*\])$"
)


@dataclass(frozen=True)
class AccessPoint:
    """Single nearby Wi-Fi AP observation."""

    source: str
    bssid: str
    ssid: str
    freq_mhz: int
    rssi_dbm: int
    security: str = ""
    age_s: str = ""


def parse_adb_scan_results(output: str, source: str = "phone") -> list[AccessPoint]:
    """Parse `adb shell cmd wifi list-scan-results` tabular output."""
    results: list[AccessPoint] = []
    for line in output.splitlines():
        match = ADB_SCAN_LINE_RE.match(line)
        if not match:
            continue
        bssid, freq, rssi, age, ssid, flags = match.groups()
        results.append(
            AccessPoint(
                source=source,
                bssid=bssid.lower(),
                ssid=ssid.strip() or "(hidden)",
                freq_mhz=int(freq),
                rssi_dbm=int(rssi),
                security=flags.strip(),
                age_s=age.strip(),
            )
        )
    return sorted(results, key=lambda ap: ap.rssi_dbm, reverse=True)


def parse_nmcli_scan_output(output: str, source: str = "laptop") -> list[AccessPoint]:
    """Parse `nmcli -t -f BSSID,SSID,FREQ,SIGNAL,SECURITY dev wifi list` output."""
    results: list[AccessPoint] = []
    for raw in output.splitlines():
        if not raw.strip():
            continue
        # nmcli escapes ':' inside BSSID as '\:'
        sentinel = "__COLON__"
        parts = raw.replace(r"\:", sentinel).split(":")
        if len(parts) < 5:
            continue
        bssid = parts[0].replace(sentinel, ":").lower()
        ssid = parts[1].replace(sentinel, ":").strip() or "(hidden)"
        freq_digits = re.sub(r"[^\d]", "", parts[2])
        freq_mhz = int(freq_digits) if freq_digits else 0
        try:
            # Convert NetworkManager 0..100% quality approximation to rough dBm
            signal_pct = int(parts[3])
            rssi_dbm = int(round((signal_pct / 2.0) - 100.0))
        except ValueError:
            rssi_dbm = -100
        security = parts[4].replace(sentinel, ":").strip()
        results.append(
            AccessPoint(
                source=source,
                bssid=bssid,
                ssid=ssid,
                freq_mhz=freq_mhz,
                rssi_dbm=rssi_dbm,
                security=security,
            )
        )
    return sorted(results, key=lambda ap: ap.rssi_dbm, reverse=True)


def parse_netsh_scan_output(output: str, source: str = "laptop:windows") -> list[AccessPoint]:
    """Parse Windows `netsh wlan show networks mode=bssid` output."""
    results: list[AccessPoint] = []
    cur_ssid = "(hidden)"
    cur_sec = ""
    cur_bssid = ""
    cur_rssi = -100
    cur_freq = 0

    def _flush() -> None:
        if cur_bssid:
            results.append(
                AccessPoint(
                    source=source,
                    bssid=cur_bssid,
                    ssid=cur_ssid or "(hidden)",
                    freq_mhz=cur_freq,
                    rssi_dbm=cur_rssi,
                    security=cur_sec,
                )
            )

    for raw in output.splitlines():
        line = raw.strip()
        if re.match(r"^SSID\s+\d+\s*:", line):
            _flush()
            cur_bssid = ""
            cur_ssid = line.split(":", 1)[1].strip() or "(hidden)"
            cur_sec = ""
        elif line.startswith("Authentication"):
            cur_sec = line.split(":", 1)[1].strip()
        elif re.match(r"^BSSID\s+\d+\s*:", line):
            _flush()
            cur_bssid = line.split(":", 1)[1].strip().lower()
            cur_rssi = -100
            cur_freq = 0
        elif line.startswith("Signal") and "%" in line:
            digits = re.sub(r"[^\d]", "", line.split(":", 1)[1])
            if digits:
                cur_rssi = int(round((int(digits) / 2.0) - 100.0))
        elif line.startswith("Channel"):
            digits = re.sub(r"[^\d]", "", line.split(":", 1)[1])
            if digits:
                ch = int(digits)
                cur_freq = 2407 + ch * 5 if ch <= 13 else 5000 + ch * 5
    _flush()
    return sorted(results, key=lambda ap: ap.rssi_dbm, reverse=True)


def scan_laptop_aps(interface: str | None = None, *, rescan: bool = True) -> list[AccessPoint]:
    """Scan nearby Wi-Fi networks on Linux (`nmcli`) or Windows (`netsh`)."""
    import sys

    if sys.platform == "win32":
        netsh = shutil.which("netsh")
        if not netsh:
            return []
        try:
            out = subprocess.check_output(
                [netsh, "wlan", "show", "networks", "mode=bssid"],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=10.0,
            )
            return parse_netsh_scan_output(out)
        except Exception:
            return []

    nmcli_bin = shutil.which("nmcli")
    if not nmcli_bin:
        return []
    cmd = [
        nmcli_bin,
        "-t",
        "-f",
        "BSSID,SSID,FREQ,SIGNAL,SECURITY",
        "dev",
        "wifi",
        "list",
    ]
    if interface:
        cmd.extend(["ifname", validate_interface_name(interface)])
    cmd.extend(["--rescan", "yes" if rescan else "no"])
    try:
        out = subprocess.check_output(cmd, stderr=subprocess.DEVNULL, text=True, timeout=10.0)
        return parse_nmcli_scan_output(out, source=f"laptop:{interface or 'auto'}")
    except Exception:
        return []


def scan_android_aps(adb_target: str, *, trigger_scan: bool = True) -> list[AccessPoint]:
    """Scan nearby Wi-Fi networks via an Android phone connected over ADB."""
    adb_bin = shutil.which("adb")
    if not adb_bin:
        return []
    safe_target = validate_adb_target(adb_target)
    try:
        if trigger_scan:
            subprocess.run(
                [adb_bin, "-s", safe_target, "shell", "cmd", "wifi", "start-scan"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=3.0,
                check=False,
            )
        out = subprocess.check_output(
            [adb_bin, "-s", safe_target, "shell", "cmd", "wifi", "list-scan-results"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=5.0,
        )
        return parse_adb_scan_results(out, source=f"phone:{safe_target}")
    except Exception:
        return []
