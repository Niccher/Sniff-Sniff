"""Fast 3-stage LAN ADB phone auto-discovery (existing devices -> mDNS -> parallel TCP:5555 probe)."""

from __future__ import annotations

import concurrent.futures
import re
import shutil
import socket
import subprocess
from dataclasses import dataclass, field

from sniff_sniff.config import validate_adb_target
from sniff_sniff.doctor import detect_lan_ip
from sniff_sniff.network_info import detect_default_route_interface
from sniff_sniff.sensors.android_adb import discover_online_adb_targets
from sniff_sniff.sensors.laptop import detect_gateway_ip

# Matches `adb mdns services` lines, e.g.:
#   adb-137972553B005679-xxxx   _adb-tls-connect._tcp   192.168.100.76:38421
MDNS_CONNECT_RE = re.compile(
    r"_adb-tls-connect\._tcp\.?\s+(\d{1,3}(?:\.\d{1,3}){3}:\d{1,5})"
)


@dataclass(frozen=True)
class AdbDiscoveryResult:
    """Summary of a LAN ADB discovery run."""

    online_devices: list[tuple[str, str]] = field(default_factory=list)
    newly_connected: list[str] = field(default_factory=list)
    probed_subnet: str = ""
    open_endpoints: list[str] = field(default_factory=list)
    used_probe: bool = False


def parse_adb_mdns_services(output: str) -> list[str]:
    """Extract `ip:port` connect targets from `adb mdns services` output."""
    found: list[str] = []
    for match in MDNS_CONNECT_RE.finditer(output):
        endpoint = match.group(1)
        if endpoint not in found:
            found.append(endpoint)
    return found


def parse_port_list(raw: str) -> tuple[int, ...]:
    """Parse a comma-separated port list (e.g., '5555,5556') into validated TCP port numbers."""
    ports: list[int] = []
    for token in raw.split(","):
        cleaned = token.strip()
        if not cleaned:
            continue
        val = int(cleaned)
        if not (1 <= val <= 65535):
            raise ValueError(f"TCP port out of range (1-65535): {val}")
        if val not in ports:
            ports.append(val)
    if not ports:
        raise ValueError("At least one valid TCP port is required")
    return tuple(ports)


def probe_tcp_port(ip: str, port: int, timeout_s: float = 0.25) -> bool:
    """Return True if TCP `ip:port` accepts a connection within `timeout_s`."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(timeout_s)
    try:
        return sock.connect_ex((ip, port)) == 0
    except OSError:
        return False
    finally:
        sock.close()


def scan_subnet_for_open_ports(
    subnet_prefix: str,
    ports: tuple[int, ...] = (5555,),
    *,
    exclude_ips: set[str] | None = None,
    timeout_s: float = 0.25,
    max_workers: int = 64,
) -> list[str]:
    """Probe `<subnet_prefix>.1..254` in parallel for open TCP ports and return `ip:port` hits."""
    excluded = exclude_ips or set()
    combos = [
        (f"{subnet_prefix}.{octet}", port)
        for octet in range(1, 255)
        for port in ports
        if f"{subnet_prefix}.{octet}" not in excluded
    ]
    if not combos:
        return []

    def _check(pair: tuple[str, int]) -> str | None:
        ip, port = pair
        return f"{ip}:{port}" if probe_tcp_port(ip, port, timeout_s=timeout_s) else None

    hits: list[str] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
        for res in pool.map(_check, combos):
            if res:
                hits.append(res)
    return hits


def adb_connect_target(target: str, *, timeout_s: float = 3.0) -> bool:
    """Run `adb connect <target>` safely and return True if connected."""
    adb_bin = shutil.which("adb")
    if not adb_bin:
        return False
    safe = validate_adb_target(target)
    try:
        out = subprocess.check_output(
            [adb_bin, "connect", safe],
            stderr=subprocess.STDOUT,
            text=True,
            timeout=timeout_s,
        )
        lowered = out.lower()
        return "connected to" in lowered or "already connected" in lowered
    except Exception:
        return False


def _query_mdns_endpoints() -> list[str]:
    adb_bin = shutil.which("adb")
    if not adb_bin:
        return []
    try:
        out = subprocess.check_output(
            [adb_bin, "mdns", "services"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=2.5,
        )
        return parse_adb_mdns_services(out)
    except Exception:
        return []


def discover_lan_adb_devices(
    *,
    interface: str | None = None,
    ports: tuple[int, ...] = (5555,),
    active_probe: bool = True,
    skip_if_already_online: bool = True,
    timeout_s: float = 0.25,
) -> AdbDiscoveryResult:
    """
    Find and connect Android ADB devices on the local network.

    1. Returns immediately if `adb devices -l` already shows an online device and
       `skip_if_already_online` is True.
    2. Checks `adb mdns services` for Android 11+ Wireless Debugging services.
    3. If `active_probe` is True, runs a fast parallel `/24` TCP probe on `ports`
       (default 5555) and invokes `adb connect` strictly on open hits.
    """
    initial_online = discover_online_adb_targets()
    existing_serials = {serial for serial, _ in initial_online}
    if skip_if_already_online and initial_online:
        return AdbDiscoveryResult(online_devices=initial_online)

    if not shutil.which("adb"):
        return AdbDiscoveryResult(online_devices=initial_online)

    newly_connected: list[str] = []
    open_endpoints: list[str] = []

    # Stage 2: mDNS wireless debugging targets
    for endpoint in _query_mdns_endpoints():
        open_endpoints.append(endpoint)
        if endpoint not in existing_serials and adb_connect_target(endpoint):
            newly_connected.append(endpoint)

    # Stage 3: Fast parallel /24 TCP probe on port 5555
    probed_subnet = ""
    used_probe = False
    if active_probe:
        resolved_iface = interface or detect_default_route_interface()
        local_ip, _ = detect_lan_ip(resolved_iface)
        gateway_ip = detect_gateway_ip(resolved_iface) if resolved_iface else None
        if local_ip and local_ip.count(".") == 3:
            prefix = ".".join(local_ip.split(".")[:3])
            probed_subnet = f"{prefix}.0/24"
            used_probe = True
            excludes = {local_ip}
            if gateway_ip:
                excludes.add(gateway_ip)
            tcp_hits = scan_subnet_for_open_ports(
                prefix,
                ports=ports,
                exclude_ips=excludes,
                timeout_s=timeout_s,
            )
            for endpoint in tcp_hits:
                if endpoint not in open_endpoints:
                    open_endpoints.append(endpoint)
                if endpoint not in existing_serials and adb_connect_target(endpoint):
                    newly_connected.append(endpoint)

    final_online = discover_online_adb_targets()
    return AdbDiscoveryResult(
        online_devices=final_online,
        newly_connected=newly_connected,
        probed_subnet=probed_subnet,
        open_endpoints=open_endpoints,
        used_probe=used_probe,
    )
