"""Hardware, Linux Wi-Fi, ADB, and LAN readiness diagnostics (`sniff-sniff doctor`)."""

from __future__ import annotations

import os
import re
import shutil
import socket
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

from sniff_sniff.config import validate_interface_name
from sniff_sniff.versioning import get_build_info

IW_DEV_IFACE_RE = re.compile(r"^\s*Interface\s+(\S+)", re.MULTILINE)
IW_LINK_SSID_RE = re.compile(r"SSID:\s*(.+)")
IW_LINK_BSSID_RE = re.compile(r"Connected to\s+([0-9a-fA-F:]{17})")
IW_LINK_SIGNAL_RE = re.compile(r"signal:\s*(-?\d+(?:\.\d+)?)\s*dBm")
IW_LINK_FREQ_RE = re.compile(r"freq:\s*(\d+(?:\.\d+)?)")
IP_ADDR_RE = re.compile(r"inet\s+(\d+\.\d+\.\d+\.\d+)/(\d+)")

CSI_KNOWN_PCI_HINTS = ("ax200", "ax210", "be200", "5300", "ar9580", "ar9380")


@dataclass(frozen=True)
class AdbDeviceInfo:
    serial: str
    state: str
    model: str = ""
    transport: str = ""


@dataclass(frozen=True)
class WifiLinkInfo:
    interface: str
    connected: bool
    ssid: str = ""
    bssid: str = ""
    signal_dbm: float | None = None
    freq_mhz: int | None = None


@dataclass
class DoctorReport:
    platform: str
    is_linux: bool
    python_version: str
    iw_available: bool
    proc_wireless_available: bool
    adb_available: bool
    pci_wifi_controllers: list[str] = field(default_factory=list)
    interfaces: list[str] = field(default_factory=list)
    active_link: WifiLinkInfo | None = None
    lan_ip: str | None = None
    subnet_cidr: str | None = None
    adb_devices: list[AdbDeviceInfo] = field(default_factory=list)
    csi_capable_hint: bool = False
    warnings: list[str] = field(default_factory=list)

    @property
    def laptop_mode_ready(self) -> bool:
        return self.is_linux and bool(self.interfaces) and (
            self.iw_available or self.proc_wireless_available
        )

    @property
    def hybrid_mode_ready(self) -> bool:
        return self.laptop_mode_ready and any(d.state == "device" for d in self.adb_devices)


def parse_iw_dev_interfaces(output: str) -> list[str]:
    """Extract wireless interface names from `iw dev` output."""
    return IW_DEV_IFACE_RE.findall(output)


def parse_iw_link(interface: str, output: str) -> WifiLinkInfo:
    """Parse `iw dev <iface> link` text into a WifiLinkInfo record."""
    if "Not connected." in output or not output.strip():
        return WifiLinkInfo(interface=interface, connected=False)
    ssid_m = IW_LINK_SSID_RE.search(output)
    bssid_m = IW_LINK_BSSID_RE.search(output)
    sig_m = IW_LINK_SIGNAL_RE.search(output)
    freq_m = IW_LINK_FREQ_RE.search(output)
    return WifiLinkInfo(
        interface=interface,
        connected=bool(bssid_m or sig_m),
        ssid=ssid_m.group(1).strip() if ssid_m else "",
        bssid=bssid_m.group(1).lower() if bssid_m else "",
        signal_dbm=float(sig_m.group(1)) if sig_m else None,
        freq_mhz=int(float(freq_m.group(1))) if freq_m else None,
    )


def parse_adb_devices_output(output: str) -> list[AdbDeviceInfo]:
    """Parse `adb devices -l` lines into structured AdbDeviceInfo objects."""
    devices: list[AdbDeviceInfo] = []
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("List of devices") or line.startswith("*"):
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        serial, state = parts[0], parts[1]
        model = ""
        for token in parts[2:]:
            if token.startswith("model:"):
                model = token.split(":", 1)[1]
        transport = "tcp" if ":" in serial else "usb"
        devices.append(AdbDeviceInfo(serial=serial, state=state, model=model, transport=transport))
    return devices


def discover_wireless_interfaces() -> list[str]:
    """Discover Linux wireless interfaces via `iw dev` and `/sys/class/net/*/wireless`."""
    found: list[str] = []
    iw_bin = shutil.which("iw")
    if iw_bin:
        try:
            out = subprocess.check_output(
                [iw_bin, "dev"], stderr=subprocess.DEVNULL, text=True, timeout=2.0
            )
            for iface in parse_iw_dev_interfaces(out):
                if iface not in found:
                    found.append(iface)
        except Exception:
            pass

    sys_net = Path("/sys/class/net")
    if sys_net.is_dir():
        for entry in sorted(sys_net.iterdir()):
            if (entry / "wireless").exists() and entry.name not in found:
                found.append(entry.name)

    return found


def detect_lan_ip(interface: str | None = None) -> tuple[str | None, str | None]:
    """Detect local IPv4 address and /prefix CIDR for LAN dashboard display."""
    ip_bin = shutil.which("ip")
    if ip_bin and interface:
        try:
            safe_iface = validate_interface_name(interface)
            out = subprocess.check_output(
                [ip_bin, "-4", "addr", "show", safe_iface],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=2.0,
            )
            match = IP_ADDR_RE.search(out)
            if match:
                ip_addr, prefix = match.group(1), match.group(2)
                octets = ip_addr.split(".")
                subnet = f"{octets[0]}.{octets[1]}.{octets[2]}.0/{prefix}"
                return ip_addr, subnet
        except Exception:
            pass

    # Fallback via non-transmitting UDP connect
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("192.0.2.1", 80))
        ip_addr = str(sock.getsockname()[0])
        octets = ip_addr.split(".")
        return ip_addr, f"{octets[0]}.{octets[1]}.{octets[2]}.0/24"
    except Exception:
        return None, None
    finally:
        sock.close()


def _detect_pci_wifi() -> list[str]:
    lspci_bin = shutil.which("lspci")
    if not lspci_bin:
        return []
    try:
        out = subprocess.check_output([lspci_bin, "-nn"], stderr=subprocess.DEVNULL, text=True, timeout=2.0)
        return [
            line.strip()
            for line in out.splitlines()
            if any(k in line.lower() for k in ("network controller", "wireless", "wi-fi"))
        ]
    except Exception:
        return []


def _query_adb_devices() -> list[AdbDeviceInfo]:
    adb_bin = shutil.which("adb")
    if not adb_bin:
        return []
    try:
        out = subprocess.check_output(
            [adb_bin, "devices", "-l"], stderr=subprocess.DEVNULL, text=True, timeout=3.0
        )
        return parse_adb_devices_output(out)
    except Exception:
        return []


def run_doctor(preferred_interface: str | None = None) -> DoctorReport:
    """Inspect local hardware, Wi-Fi interfaces, ADB devices, and LAN readiness."""
    is_linux = sys.platform.startswith("linux")
    iw_bin = shutil.which("iw")
    adb_bin = shutil.which("adb")
    proc_wireless = Path("/proc/net/wireless").is_file()

    report = DoctorReport(
        platform=f"{sys.platform} ({os.uname().release})" if hasattr(os, "uname") else sys.platform,
        is_linux=is_linux,
        python_version=f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        iw_available=iw_bin is not None,
        proc_wireless_available=proc_wireless,
        adb_available=adb_bin is not None,
        pci_wifi_controllers=_detect_pci_wifi() if is_linux else [],
        interfaces=discover_wireless_interfaces() if is_linux else [],
        adb_devices=_query_adb_devices(),
    )

    report.csi_capable_hint = any(
        hint in ctrl.lower() for ctrl in report.pci_wifi_controllers for hint in CSI_KNOWN_PCI_HINTS
    )

    chosen_iface: str | None = None
    if preferred_interface:
        chosen_iface = validate_interface_name(preferred_interface)
        if chosen_iface not in report.interfaces:
            report.interfaces.insert(0, chosen_iface)
    elif report.interfaces:
        chosen_iface = report.interfaces[0]

    if is_linux and chosen_iface and iw_bin:
        try:
            out = subprocess.check_output(
                [iw_bin, "dev", chosen_iface, "link"],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=2.0,
            )
            report.active_link = parse_iw_link(chosen_iface, out)
        except Exception:
            report.active_link = WifiLinkInfo(interface=chosen_iface, connected=False)

    report.lan_ip, report.subnet_cidr = detect_lan_ip(chosen_iface)

    if not is_linux:
        report.warnings.append(
            "Live laptop Wi-Fi sensing requires Linux (`iw` or `/proc/net/wireless`). Offline `replay` still works."
        )
    elif not report.interfaces:
        report.warnings.append(
            "No Linux wireless interface found. Connect a Wi-Fi adapter or use `replay` mode."
        )
    elif report.active_link and not report.active_link.connected:
        report.warnings.append(
            f"Interface {report.active_link.interface} is not currently associated with a Wi-Fi AP."
        )

    if not report.adb_available:
        report.warnings.append(
            "`adb` not installed; standalone laptop mode works, but Android hybrid mode requires `android-tools-adb`."
        )
    elif not any(d.state == "device" for d in report.adb_devices):
        report.warnings.append(
            "No online ADB devices detected. Connect via USB or `adb connect <phone-ip>:<port>` for hybrid mode."
        )

    return report


def format_doctor_report(report: DoctorReport, port: int = 8765) -> str:
    """Render a clear, human-readable readiness report for the terminal."""
    build = get_build_info()
    lines: list[str] = [
        f"Sniff Sniff v{build.version} ({build.commit_hash}) — Hardware & Environment Doctor",
        "=" * 64,
        f"Platform:          {report.platform}",
        f"Python:            {report.python_version}",
        f"Linux `iw` tool:   {'OK' if report.iw_available else 'MISSING'}",
        f"/proc/net/wireless:{' OK' if report.proc_wireless_available else ' MISSING'}",
        f"ADB binary:        {'OK' if report.adb_available else 'MISSING'}",
    ]

    if report.pci_wifi_controllers:
        lines.append("Wi-Fi hardware:")
        for ctrl in report.pci_wifi_controllers:
            lines.append(f"  - {ctrl}")
        if report.csi_capable_hint:
            lines.append("Sensing verdict:   [CSI & RSSI Ready] Works for RSSI sensing and raw CSI Wi-Fi camera imaging.")
        else:
            lines.append(
                "Sensing verdict:   [RSSI Ready · No Raw CSI] Works out-of-the-box for RSSI room motion & presence."
            )
            lines.append(
                "                   Raw CSI subcarrier imaging is not exposed by stock firmware (add ESP32-S3 or Intel AX200/AX210 for CSI)."
            )
    elif not report.interfaces:
        lines.append(
            "Sensing verdict:   [No Wi-Fi Card] Local Wi-Fi sensing unavailable; connect a USB Wi-Fi adapter or an Android phone via ADB."
        )

    lines.append(f"Interfaces:        {', '.join(report.interfaces) if report.interfaces else 'none'}")
    if report.active_link:
        lk = report.active_link
        if lk.connected:
            sig = f"{lk.signal_dbm:.0f} dBm" if lk.signal_dbm is not None else "n/a"
            freq = f"{lk.freq_mhz} MHz" if lk.freq_mhz is not None else "n/a"
            lines.append(f"Active link:       {lk.interface} -> {lk.ssid or '(hidden)'} ({sig}, {freq}, BSSID {lk.bssid or 'n/a'})")
        else:
            lines.append(f"Active link:       {lk.interface} (not connected)")

    if report.adb_devices:
        lines.append("ADB devices:")
        for dev in report.adb_devices:
            model_str = f" [{dev.model}]" if dev.model else ""
            lines.append(f"  - {dev.serial} ({dev.state}, {dev.transport}){model_str}")
    else:
        lines.append("ADB devices:       none")

    lines.append("-" * 64)
    lines.append(f"Standalone Laptop Mode:  {'READY' if report.laptop_mode_ready else 'NOT READY'}")
    lines.append(f"Hybrid (Laptop + Phone): {'READY' if report.hybrid_mode_ready else 'NOT READY (runs laptop-only in auto mode)'}")

    if report.lan_ip:
        lines.append(f"Local Dashboard URL:     http://127.0.0.1:{port}")
        lines.append(f"Phone LAN URL (--lan):   http://{report.lan_ip}:{port}")
        if report.subnet_cidr:
            lines.append(
                f"Firewall hint (UFW):     sudo ufw allow from {report.subnet_cidr} to any port {port} proto tcp"
            )

    if report.warnings:
        lines.append("-" * 64)
        lines.append("Notes:")
        for w in report.warnings:
            lines.append(f"  * {w}")

    return "\n".join(lines)
