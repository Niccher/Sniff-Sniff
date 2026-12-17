"""Hardware inspection, Wi-Fi NIC stickers, phone specs, and LAN device discovery."""

from __future__ import annotations

import concurrent.futures
import re
import shutil
import socket
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sniff_sniff.config import validate_adb_target, validate_interface_name
from sniff_sniff.doctor import (
    CSI_KNOWN_PCI_HINTS,
    detect_lan_ip,
    discover_wireless_interfaces,
    parse_iw_link,
)
from sniff_sniff.sensors.laptop import detect_gateway_ip

# Regex patterns for Linux `iw`, `lspci`, and `ip neigh` outputs
IW_ADDR_RE = re.compile(r"addr\s+([0-9a-fA-F:]{17})")
IW_CHANNEL_RE = re.compile(r"channel\s+(\d+)\s+\((\d+)\s*MHz\)(?:,\s*width:\s*(\d+\s*MHz))?")
IW_TXPOWER_RE = re.compile(r"txpower\s+(-?\d+(?:\.\d+)?)\s*dBm")
IW_TX_BITRATE_RE = re.compile(r"tx bitrate:\s*(\d+(?:\.\d+)?)\s*MBit/s")
IW_RX_BITRATE_RE = re.compile(r"rx bitrate:\s*(\d+(?:\.\d+)?)\s*MBit/s")
IW_TX_RETRIES_RE = re.compile(r"tx retries:\s*(\d+)")
IW_TX_FAILED_RE = re.compile(r"tx failed:\s*(\d+)")
PCI_HEADER_RE = re.compile(
    r"^[0-9a-fA-F:.]+\s+(?:Network controller|Ethernet controller|Wireless).*?:\s*(.+?)\s+\[([0-9a-fA-F]{4}:[0-9a-fA-F]{4})\]"
)
PCI_DRIVER_RE = re.compile(r"Kernel driver in use:\s*(\S+)")
IP_NEIGH_RE = re.compile(
    r"^(\d+\.\d+\.\d+\.\d+)(?:\s+dev\s+(\S+))?(?:\s+lladdr\s+([0-9a-fA-F:]{17}))?\s+([A-Z]+)"
)
DEFAULT_ROUTE_DEV_RE = re.compile(r"default\s+via\s+\d+\.\d+\.\d+\.\d+\s+dev\s+(\S+)")
ARP_WIN_RE = re.compile(
    r"^\s*(\d+\.\d+\.\d+\.\d+)\s+([0-9a-fA-F]{2}(?:-[0-9a-fA-F]{2}){5})\s+(\S+)"
)
ARP_MAC_RE = re.compile(
    r"^\S+\s+\((\d+\.\d+\.\d+\.\d+)\)\s+at\s+([0-9a-fA-F:]{7,17})\s+on\s+(\S+)"
)


@dataclass(frozen=True)
class SensingVerdict:
    """Clear hardware compatibility verdict for Wi-Fi RSSI sensing vs. raw CSI camera imaging."""

    tier: str  # "csi_ready" | "rssi_supported" | "unsupported"
    compatible_for_rssi: bool
    compatible_for_csi: bool
    badge_text: str
    headline: str
    message: str
    upgrade_hint: str
    alert_variant: str  # "success" | "info" | "warning" | "danger"

    def to_dict(self) -> dict[str, Any]:
        return {
            "tier": self.tier,
            "compatible_for_rssi": self.compatible_for_rssi,
            "compatible_for_csi": self.compatible_for_csi,
            "badge_text": self.badge_text,
            "headline": self.headline,
            "message": self.message,
            "upgrade_hint": self.upgrade_hint,
            "alert_variant": self.alert_variant,
        }


@dataclass(frozen=True)
class HardwareSticker:
    """Visual hardware badge rendered on Laptop/Phone cards with Bootstrap tooltip/popover."""

    text: str
    icon: str
    variant: str
    tooltip: str

    def to_dict(self) -> dict[str, str]:
        return {
            "text": self.text,
            "icon": self.icon,
            "variant": self.variant,
            "tooltip": self.tooltip,
        }


@dataclass
class NetworkCardInfo:
    """Detailed snapshot of the local Linux Wi-Fi network card and link telemetry."""

    interface: str = ""
    mac_address: str = ""
    ipv4: str = ""
    subnet_cidr: str = ""
    gateway_ip: str = ""
    chipset: str = "Unknown Wi-Fi Adapter"
    pci_id: str = ""
    driver: str = ""
    ssid: str = ""
    bssid: str = ""
    freq_mhz: int | None = None
    band: str = ""
    channel: int | None = None
    channel_width: str = ""
    tx_power_dbm: float | None = None
    signal_dbm: float | None = None
    tx_bitrate_mbps: float | None = None
    rx_bitrate_mbps: float | None = None
    tx_retries: int | None = None
    tx_failed: int | None = None
    monitor_mode_supported: bool = False
    csi_capable: bool = False
    supported_modes: list[str] = field(default_factory=list)
    stickers: list[HardwareSticker] = field(default_factory=list)
    verdict: SensingVerdict | None = None

    def to_dict(self) -> dict[str, Any]:
        verdict_obj = self.verdict or evaluate_chipset_verdict(self)
        return {
            "interface": self.interface,
            "mac_address": self.mac_address,
            "ipv4": self.ipv4,
            "subnet_cidr": self.subnet_cidr,
            "gateway_ip": self.gateway_ip,
            "chipset": self.chipset,
            "pci_id": self.pci_id,
            "driver": self.driver,
            "ssid": self.ssid,
            "bssid": self.bssid,
            "freq_mhz": self.freq_mhz,
            "band": self.band,
            "channel": self.channel,
            "channel_width": self.channel_width,
            "tx_power_dbm": self.tx_power_dbm,
            "signal_dbm": self.signal_dbm,
            "tx_bitrate_mbps": self.tx_bitrate_mbps,
            "rx_bitrate_mbps": self.rx_bitrate_mbps,
            "tx_retries": self.tx_retries,
            "tx_failed": self.tx_failed,
            "monitor_mode_supported": self.monitor_mode_supported,
            "csi_capable": self.csi_capable,
            "supported_modes": list(self.supported_modes),
            "stickers": [s.to_dict() for s in self.stickers],
            "verdict": verdict_obj.to_dict(),
        }


@dataclass
class PhoneHardwareInfo:
    """Hardware identity and capability stickers for a connected Android ADB device."""

    serial: str
    transport: str
    brand: str = ""
    model: str = ""
    android_version: str = ""
    soc: str = ""
    ip_address: str = ""
    stickers: list[HardwareSticker] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "serial": self.serial,
            "transport": self.transport,
            "brand": self.brand,
            "model": self.model,
            "android_version": self.android_version,
            "soc": self.soc,
            "ip_address": self.ip_address,
            "stickers": [s.to_dict() for s in self.stickers],
        }


@dataclass(frozen=True)
class LanDevice:
    """Single IPv4 host observed on the local network."""

    ip: str
    mac: str
    interface: str
    state: str
    role: str
    hostname: str = ""
    is_local: bool = False
    is_gateway: bool = False
    is_adb_phone: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "ip": self.ip,
            "mac": self.mac,
            "interface": self.interface,
            "state": self.state,
            "role": self.role,
            "hostname": self.hostname,
            "is_local": self.is_local,
            "is_gateway": self.is_gateway,
            "is_adb_phone": self.is_adb_phone,
        }


def freq_to_band_and_channel(freq_mhz: int | None) -> tuple[str, int | None]:
    """Map Wi-Fi center frequency (MHz) to human-readable band and IEEE channel number."""
    if not freq_mhz:
        return "", None
    if 2412 <= freq_mhz <= 2472:
        return "2.4 GHz", (freq_mhz - 2407) // 5
    if freq_mhz == 2484:
        return "2.4 GHz", 14
    if 5180 <= freq_mhz <= 5885:
        return "5 GHz", (freq_mhz - 5000) // 5
    if 5955 <= freq_mhz <= 7115:
        return "6 GHz", (freq_mhz - 5950) // 5
    return f"{freq_mhz} MHz", None


def parse_lspci_wifi_details(output: str) -> tuple[str, str, str]:
    """Extract (chipset_name, pci_id, kernel_driver) from `lspci -nnk` output."""
    lines = output.splitlines()
    for idx, line in enumerate(lines):
        if "network controller" not in line.lower() and "wireless" not in line.lower():
            continue
        header_m = PCI_HEADER_RE.match(line.strip())
        if not header_m:
            continue
        chipset, pci_id = header_m.group(1).strip(), header_m.group(2).lower()
        driver = ""
        for sub in lines[idx + 1 : idx + 6]:
            if not sub.startswith((" ", "\t")):
                break
            drv_m = PCI_DRIVER_RE.search(sub)
            if drv_m:
                driver = drv_m.group(1)
                break
        return chipset, pci_id, driver
    return "", "", ""


def parse_iw_dev_details(output: str, interface: str) -> dict[str, Any]:
    """Parse MAC address, channel, width, and TX power for `interface` from `iw dev`."""
    in_block = False
    details: dict[str, Any] = {}
    for line in output.splitlines():
        stripped = line.strip()
        if stripped.startswith("Interface "):
            in_block = stripped.split()[1] == interface
            continue
        if not in_block:
            continue
        if stripped.startswith("phy#") or stripped.startswith("Unnamed"):
            in_block = False
            continue
        addr_m = IW_ADDR_RE.search(stripped)
        if addr_m:
            details["mac_address"] = addr_m.group(1).lower()
        ch_m = IW_CHANNEL_RE.search(stripped)
        if ch_m:
            details["channel"] = int(ch_m.group(1))
            details["freq_mhz"] = int(ch_m.group(2))
            if ch_m.group(3):
                details["channel_width"] = ch_m.group(3)
        tx_m = IW_TXPOWER_RE.search(stripped)
        if tx_m:
            details["tx_power_dbm"] = float(tx_m.group(1))
    return details


def parse_iw_station_dump(output: str) -> dict[str, Any]:
    """Parse TX/RX bitrates and packet retry/failure counters from `iw dev <iface> station dump`."""
    stats: dict[str, Any] = {}
    tx_b = IW_TX_BITRATE_RE.search(output)
    rx_b = IW_RX_BITRATE_RE.search(output)
    tx_r = IW_TX_RETRIES_RE.search(output)
    tx_f = IW_TX_FAILED_RE.search(output)
    if tx_b:
        stats["tx_bitrate_mbps"] = float(tx_b.group(1))
    if rx_b:
        stats["rx_bitrate_mbps"] = float(rx_b.group(1))
    if tx_r:
        stats["tx_retries"] = int(tx_r.group(1))
    if tx_f:
        stats["tx_failed"] = int(tx_f.group(1))
    return stats


def parse_iw_phy_modes(output: str) -> list[str]:
    """Extract supported interface modes (managed, monitor, AP, etc.) from `iw list`."""
    modes: list[str] = []
    in_modes = False
    for line in output.splitlines():
        if "Supported interface modes:" in line:
            in_modes = True
            continue
        if in_modes:
            stripped = line.strip()
            if stripped.startswith("* "):
                mode_name = stripped[2:].strip()
                if mode_name not in modes:
                    modes.append(mode_name)
            elif stripped:
                in_modes = False
    return modes


def parse_ip_neigh(
    output: str,
    *,
    local_ip: str = "",
    local_mac: str = "",
    local_iface: str = "",
    gateway_ip: str = "",
    phone_ips: set[str] | None = None,
) -> list[LanDevice]:
    """Parse `ip -4 neigh show` lines and annotate Router, Laptop, and ADB Phone roles."""
    phones = phone_ips or set()
    by_ip: dict[str, LanDevice] = {}

    for raw_line in output.splitlines():
        match = IP_NEIGH_RE.match(raw_line.strip())
        if not match:
            continue
        ip_addr, dev, mac, state = match.groups()
        if state == "FAILED":
            continue
        dev_name = dev or local_iface or "wlan"
        mac_clean = (mac or "").lower()
        is_gw = bool(gateway_ip and ip_addr == gateway_ip)
        is_phone = ip_addr in phones
        is_local = bool(local_ip and ip_addr == local_ip)
        role = (
            "Gateway / Router"
            if is_gw
            else "ADB Phone"
            if is_phone
            else "This Laptop"
            if is_local
            else "LAN Host"
        )
        by_ip[ip_addr] = LanDevice(
            ip=ip_addr,
            mac=mac_clean or "unknown",
            interface=dev_name,
            state=state,
            role=role,
            is_local=is_local,
            is_gateway=is_gw,
            is_adb_phone=is_phone,
        )

    # Always include the local host NIC so the table gives a complete picture
    if local_ip and local_ip not in by_ip:
        by_ip[local_ip] = LanDevice(
            ip=local_ip,
            mac=local_mac or "local",
            interface=local_iface or "wlan",
            state="LOCAL",
            role="This Laptop",
            hostname=socket.gethostname(),
            is_local=True,
        )

    def _sort_key(d: LanDevice) -> tuple[int, tuple[int, ...]]:
        rank = 0 if d.is_gateway else 1 if d.is_local else 2 if d.is_adb_phone else 3 if d.state == "REACHABLE" else 4
        try:
            ip_tuple = tuple(int(p) for p in d.ip.split("."))
        except ValueError:
            ip_tuple = (255, 255, 255, 255)
        return (rank, ip_tuple)

    return sorted(by_ip.values(), key=_sort_key)


def evaluate_chipset_verdict(info: NetworkCardInfo) -> SensingVerdict:
    """Evaluate whether the detected Wi-Fi chipset is suitable for RSSI sensing and/or CSI imaging."""
    has_wifi = bool(
        info.interface
        and (
            info.ssid
            or info.signal_dbm is not None
            or info.freq_mhz is not None
            or info.monitor_mode_supported
            or any(k in info.chipset.lower() for k in ("wireless", "wi-fi", "wifi", "wlan", "802.11"))
            or any(k in info.driver.lower() for k in ("iwl", "ath", "rtw", "rtl", "brcm", "mt7", "wl"))
        )
    )

    if not has_wifi:
        return SensingVerdict(
            tier="unsupported",
            compatible_for_rssi=False,
            compatible_for_csi=False,
            badge_text="No Wi-Fi Sensing Card",
            headline="No compatible local Wi-Fi sensing chipset detected",
            message=(
                "No active wireless adapter was detected on this host (wired Ethernet cannot sense "
                "through-air RF motion). Connect a Wi-Fi adapter, or attach an Android phone via "
                "Phone Access -> Scan LAN & Attach Phone."
            ),
            upgrade_hint="Plug in a USB Wi-Fi adapter, connect an Android phone via ADB, or add an ESP32-S3 CSI board.",
            alert_variant="warning",
        )

    short_chip = info.chipset.replace("Intel Corporation ", "Intel ").replace("Corporation ", "")
    if info.csi_capable:
        return SensingVerdict(
            tier="csi_ready",
            compatible_for_rssi=True,
            compatible_for_csi=True,
            badge_text="CSI & RSSI Ready",
            headline=f"{short_chip} is ready for both RSSI sensing and raw CSI Wi-Fi imaging",
            message=(
                f"Your {short_chip} ({info.driver or 'wireless driver'}) works out-of-the-box for live "
                "RSSI motion sensing and is on the known hardware list for raw Channel State Information (CSI) "
                "extraction via PicoScenes / Linux CSI tools."
            ),
            upgrade_hint="Pair with an Android phone in Hybrid Mode for two-path coverage, or connect PicoScenes for subcarrier imaging.",
            alert_variant="success",
        )

    monitor_note = (
        " It also supports passive monitor-mode beacon sniffing (`sudo ./sniff monitor`)."
        if info.monitor_mode_supported
        else ""
    )
    return SensingVerdict(
        tier="rssi_supported",
        compatible_for_rssi=True,
        compatible_for_csi=False,
        badge_text="RSSI Ready · No Raw CSI",
        headline=f"{short_chip} works for Wi-Fi RSSI motion sensing (raw CSI not exposed)",
        message=(
            f"Your {short_chip} ({info.driver or 'stock driver'}) works out-of-the-box for room motion, "
            f"presence, and multi-AP RF disturbance detection.{monitor_note} However, its stock firmware "
            "hides raw Channel State Information (CSI) subcarriers required for fine 3D pose 'Wi-Fi camera' imaging."
        ),
        upgrade_hint="For true raw CSI subcarrier imaging, add an ESP32-S3 (~$8 USB) or upgrade the M.2 card to an Intel AX200/AX210.",
        alert_variant="info",
    )


def build_laptop_stickers(info: NetworkCardInfo) -> list[HardwareSticker]:
    """Generate descriptive UI hardware stickers with tooltip explanations for the laptop NIC."""
    stickers: list[HardwareSticker] = []
    short_chip = info.chipset.replace("Intel Corporation ", "Intel ").replace("Corporation ", "")
    stickers.append(
        HardwareSticker(
            text=short_chip[:32],
            icon="bi-wifi",
            variant="info",
            tooltip=f"PCIe/USB Wi-Fi controller: {info.chipset}" + (f" [{info.pci_id}]" if info.pci_id else ""),
        )
    )
    if info.driver:
        stickers.append(
            HardwareSticker(
                text=info.driver,
                icon="bi-cpu",
                variant="secondary",
                tooltip=f"Active Linux kernel driver module: {info.driver}",
            )
        )
    if info.band:
        ch_part = f" · Ch {info.channel}" if info.channel else ""
        w_part = f" · {info.channel_width}" if info.channel_width else ""
        stickers.append(
            HardwareSticker(
                text=f"{info.band}{ch_part}{w_part}",
                icon="bi-broadcast",
                variant="primary",
                tooltip=f"Operating radio channel ({info.freq_mhz} MHz){w_part}",
            )
        )
    stickers.append(
        HardwareSticker(
            text="Monitor OK" if info.monitor_mode_supported else "Managed Mode",
            icon="bi-eye" if info.monitor_mode_supported else "bi-shield-check",
            variant="success" if info.monitor_mode_supported else "secondary",
            tooltip=(
                "Adapter supports passive 802.11 monitor mode."
                if info.monitor_mode_supported
                else "Operating in standard managed client mode."
            ),
        )
    )
    stickers.append(
        HardwareSticker(
            text="CSI Ready" if info.csi_capable else "RSSI Tier (No CSI)",
            icon="bi-activity",
            variant="success" if info.csi_capable else "warning",
            tooltip=(
                "Chipset is known to support raw CSI extraction via PicoScenes/Linux CSI."
                if info.csi_capable
                else "Stock driver exposes 1-dBm RSSI only; raw subcarrier CSI requires ESP32-S3 or Intel AX200/AX210."
            ),
        )
    )
    return stickers


def build_phone_stickers(info: PhoneHardwareInfo) -> list[HardwareSticker]:
    """Generate descriptive UI hardware stickers with tooltips for a connected Android phone."""
    stickers: list[HardwareSticker] = []
    model_txt = (info.model or info.serial).replace("_", " ")
    stickers.append(
        HardwareSticker(
            text=model_txt,
            icon="bi-phone",
            variant="warning",
            tooltip=f"Android device model ({info.brand or 'Android'}) · Serial: {info.serial}",
        )
    )
    if info.android_version:
        stickers.append(
            HardwareSticker(
                text=f"Android {info.android_version}",
                icon="bi-android2",
                variant="success",
                tooltip=f"Android OS release {info.android_version}",
            )
        )
    if info.soc:
        stickers.append(
            HardwareSticker(
                text=info.soc,
                icon="bi-cpu",
                variant="secondary",
                tooltip=f"System-on-Chip / Wi-Fi platform: {info.soc}",
            )
        )
    stickers.append(
        HardwareSticker(
            text="ADB Wi-Fi" if info.transport == "tcp" else "ADB USB",
            icon="bi-router" if info.transport == "tcp" else "bi-usb-plug",
            variant="info",
            tooltip=(
                f"Connected over TCP/Wi-Fi ADB ({info.serial})"
                if info.transport == "tcp"
                else f"Connected over USB ADB ({info.serial})"
            ),
        )
    )
    stickers.append(
        HardwareSticker(
            text="RSSI Tier (Stock HAL)",
            icon="bi-activity",
            variant="secondary",
            tooltip="Unrooted stock Android reports cached 1-dBm RSSI via `cmd wifi status` (~1-3s HAL refresh).",
        )
    )
    return stickers


def detect_default_route_interface() -> str | None:
    """Return the active default-route interface on Linux (supports wired Ethernet fallback)."""
    ip_bin = shutil.which("ip")
    if not ip_bin:
        return None
    try:
        out = subprocess.check_output(
            [ip_bin, "route", "show", "default"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=1.5,
        )
        match = DEFAULT_ROUTE_DEV_RE.search(out)
        if match:
            return validate_interface_name(match.group(1))
    except Exception:
        return None
    return None


def _normalize_mac(raw_mac: str) -> str:
    """Normalize hyphenated or short-octet MAC strings into lowercase colon-separated hex."""
    cleaned = raw_mac.strip().lower().replace("-", ":")
    parts = cleaned.split(":")
    if len(parts) == 6:
        return ":".join(p.zfill(2) for p in parts)
    return cleaned


def parse_arp_a(
    output: str,
    *,
    local_ip: str = "",
    local_mac: str = "",
    gateway_ip: str = "",
    phone_ips: set[str] | None = None,
) -> list[LanDevice]:
    """Parse Windows or macOS `arp -a` output into normalized LanDevice entries."""
    phones = phone_ips or set()
    by_ip: dict[str, LanDevice] = {}

    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        win_m = ARP_WIN_RE.match(line)
        if win_m:
            ip_addr, mac_raw, kind = win_m.groups()
            mac = _normalize_mac(mac_raw)
            if mac == "ff:ff:ff:ff:ff:ff":
                continue
            dev_name = "lan"
            state = "REACHABLE" if kind.lower() == "dynamic" else kind.upper()
        else:
            mac_m = ARP_MAC_RE.match(line)
            if not mac_m:
                continue
            ip_addr, mac_raw, dev_name = mac_m.groups()
            mac = _normalize_mac(mac_raw)
            if mac == "ff:ff:ff:ff:ff:ff":
                continue
            state = "REACHABLE"

        is_gw = bool(gateway_ip and ip_addr == gateway_ip)
        is_phone = ip_addr in phones
        is_local = bool(local_ip and ip_addr == local_ip)
        role = (
            "Gateway / Router"
            if is_gw
            else "ADB Phone"
            if is_phone
            else "This Laptop"
            if is_local
            else "LAN Host"
        )
        by_ip[ip_addr] = LanDevice(
            ip=ip_addr,
            mac=mac,
            interface=dev_name,
            state=state,
            role=role,
            is_local=is_local,
            is_gateway=is_gw,
            is_adb_phone=is_phone,
        )

    if local_ip and local_ip not in by_ip:
        by_ip[local_ip] = LanDevice(
            ip=local_ip,
            mac=local_mac or "local",
            interface="local",
            state="LOCAL",
            role="This Laptop",
            hostname=socket.gethostname(),
            is_local=True,
        )

    return sorted(
        by_ip.values(),
        key=lambda d: (
            0 if d.is_gateway else 1 if d.is_local else 2 if d.is_adb_phone else 3,
            tuple(int(p) for p in d.ip.split(".")) if d.ip.count(".") == 3 else (255,),
        ),
    )


def inspect_network_card(preferred_interface: str | None = None) -> NetworkCardInfo:
    """Gather comprehensive details about the local Wi-Fi (or fallback wired) network card."""
    info = NetworkCardInfo()
    if not sys.platform.startswith("linux"):
        ip_addr, subnet = detect_lan_ip(None)
        info.ipv4 = ip_addr or ""
        info.subnet_cidr = subnet or ""
        info.chipset = f"{sys.platform.upper()} Wi-Fi Adapter"
        info.stickers = build_laptop_stickers(info)
        return info

    interfaces = discover_wireless_interfaces()
    iface = preferred_interface or (interfaces[0] if interfaces else "") or (
        detect_default_route_interface() or ""
    )
    if iface:
        info.interface = validate_interface_name(iface)

    # PCI chipset & kernel driver
    lspci_bin = shutil.which("lspci")
    if lspci_bin:
        try:
            out = subprocess.check_output(
                [lspci_bin, "-nnk"], stderr=subprocess.DEVNULL, text=True, timeout=2.0
            )
            chip, pci_id, drv = parse_lspci_wifi_details(out)
            if chip:
                info.chipset = chip
                info.pci_id = pci_id
                info.driver = drv
                info.csi_capable = any(h in chip.lower() for h in CSI_KNOWN_PCI_HINTS)
        except Exception:
            pass

    iw_bin = shutil.which("iw")
    if iw_bin and info.interface:
        try:
            dev_out = subprocess.check_output(
                [iw_bin, "dev"], stderr=subprocess.DEVNULL, text=True, timeout=2.0
            )
            dev_details = parse_iw_dev_details(dev_out, info.interface)
            info.mac_address = str(dev_details.get("mac_address", ""))
            info.channel = dev_details.get("channel")
            info.freq_mhz = dev_details.get("freq_mhz")
            info.channel_width = str(dev_details.get("channel_width", ""))
            info.tx_power_dbm = dev_details.get("tx_power_dbm")
        except Exception:
            pass

        try:
            link_out = subprocess.check_output(
                [iw_bin, "dev", info.interface, "link"],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=2.0,
            )
            link = parse_iw_link(info.interface, link_out)
            info.ssid = link.ssid
            info.bssid = link.bssid
            info.signal_dbm = link.signal_dbm
            if link.freq_mhz:
                info.freq_mhz = link.freq_mhz
        except Exception:
            pass

        try:
            sta_out = subprocess.check_output(
                [iw_bin, "dev", info.interface, "station", "dump"],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=2.0,
            )
            sta = parse_iw_station_dump(sta_out)
            info.tx_bitrate_mbps = sta.get("tx_bitrate_mbps")
            info.rx_bitrate_mbps = sta.get("rx_bitrate_mbps")
            info.tx_retries = sta.get("tx_retries")
            info.tx_failed = sta.get("tx_failed")
        except Exception:
            pass

        try:
            phy_out = subprocess.check_output(
                [iw_bin, "list"], stderr=subprocess.DEVNULL, text=True, timeout=2.5
            )
            info.supported_modes = parse_iw_phy_modes(phy_out)
            info.monitor_mode_supported = "monitor" in info.supported_modes
        except Exception:
            pass

    if not info.mac_address and info.interface:
        mac_file = Path(f"/sys/class/net/{info.interface}/address")
        if mac_file.is_file():
            try:
                info.mac_address = mac_file.read_text(encoding="utf-8").strip().lower()
            except Exception:
                pass

    ip_addr, subnet = detect_lan_ip(info.interface or None)
    info.ipv4 = ip_addr or ""
    info.subnet_cidr = subnet or ""
    if info.interface:
        info.gateway_ip = detect_gateway_ip(info.interface) or ""

    band, ch = freq_to_band_and_channel(info.freq_mhz)
    info.band = band
    if info.channel is None and ch is not None:
        info.channel = ch

    info.stickers = build_laptop_stickers(info)
    info.verdict = evaluate_chipset_verdict(info)
    return info


def inspect_phone_hardware(adb_target: str) -> PhoneHardwareInfo:
    """Query model, Android version, and SoC from a connected ADB device in one call."""
    safe_target = validate_adb_target(adb_target)
    transport = "tcp" if ":" in safe_target else "usb"
    ip_hint = safe_target.split(":", 1)[0] if transport == "tcp" else ""
    info = PhoneHardwareInfo(serial=safe_target, transport=transport, ip_address=ip_hint)

    adb_bin = shutil.which("adb")
    if adb_bin:
        try:
            out = subprocess.check_output(
                [
                    adb_bin,
                    "-s",
                    safe_target,
                    "shell",
                    "getprop ro.product.brand; echo ---; getprop ro.product.model; echo ---; "
                    "getprop ro.build.version.release; echo ---; getprop ro.board.platform",
                ],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=3.0,
            )
            parts = [p.strip() for p in out.split("---")]
            if len(parts) >= 4:
                info.brand = parts[0]
                info.model = parts[1]
                info.android_version = parts[2]
                info.soc = parts[3]
        except Exception:
            pass

    info.stickers = build_phone_stickers(info)
    return info


def _quick_arp_probe(subnet_prefix: str) -> None:
    """Send polite non-blocking UDP probes across /24 hosts to populate the OS ARP table."""
    def _poke(host_octet: int) -> None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(0.05)
        try:
            sock.sendto(b"", (f"{subnet_prefix}.{host_octet}", 9))
        except Exception:
            pass
        finally:
            sock.close()

    with concurrent.futures.ThreadPoolExecutor(max_workers=48) as pool:
        list(pool.map(_poke, range(1, 255)))


def discover_lan_devices(
    interface: str | None = None,
    *,
    active_sweep: bool = False,
    phone_ips: set[str] | None = None,
) -> list[LanDevice]:
    """List IPv4 hosts visible on the local network (Linux ip neigh or Windows/macOS arp -a)."""
    resolved_iface = interface
    if sys.platform.startswith("linux") and not resolved_iface:
        resolved_iface = detect_default_route_interface()

    local_ip, _ = detect_lan_ip(resolved_iface)
    gateway_ip = detect_gateway_ip(resolved_iface) if (sys.platform.startswith("linux") and resolved_iface) else None

    if active_sweep and local_ip and local_ip.count(".") == 3:
        prefix = ".".join(local_ip.split(".")[:3])
        _quick_arp_probe(prefix)

    if not sys.platform.startswith("linux"):
        arp_bin = shutil.which("arp")
        if not arp_bin:
            return []
        try:
            out = subprocess.check_output(
                [arp_bin, "-a"], stderr=subprocess.DEVNULL, text=True, timeout=3.0
            )
            return parse_arp_a(
                out,
                local_ip=local_ip or "",
                gateway_ip=gateway_ip or "",
                phone_ips=phone_ips,
            )
        except Exception:
            return []

    local_mac = ""
    if resolved_iface:
        mac_file = Path(f"/sys/class/net/{validate_interface_name(resolved_iface)}/address")
        if mac_file.is_file():
            try:
                local_mac = mac_file.read_text(encoding="utf-8").strip().lower()
            except Exception:
                pass

    ip_bin = shutil.which("ip")
    raw_out = ""
    if ip_bin:
        try:
            cmd = [ip_bin, "-4", "neigh", "show"]
            if resolved_iface:
                cmd.extend(["dev", validate_interface_name(resolved_iface)])
            raw_out = subprocess.check_output(cmd, stderr=subprocess.DEVNULL, text=True, timeout=2.5)
        except Exception:
            raw_out = ""

    return parse_ip_neigh(
        raw_out,
        local_ip=local_ip or "",
        local_mac=local_mac,
        local_iface=resolved_iface or "",
        gateway_ip=gateway_ip or "",
        phone_ips=phone_ips,
    )
