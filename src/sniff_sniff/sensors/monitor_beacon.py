"""Pure-Python 802.11 Radiotap passive beacon sniffer (Linux monitor mode lab tool)."""

from __future__ import annotations

import os
import shutil
import signal
import socket
import struct
import subprocess
import sys
import time
from dataclasses import dataclass

from sniff_sniff.config import LAPTOP_PROFILE, validate_interface_name
from sniff_sniff.doctor import discover_wireless_interfaces
from sniff_sniff.dsp.detector import AdaptiveMotionDetector

# Standard Radiotap fields preceding bit 5 (dBm Antenna Signal): (bit, size_bytes, alignment)
RADIOTAP_PRE_SIGNAL_FIELDS: tuple[tuple[int, int, int], ...] = (
    (0, 8, 8),  # TSFT
    (1, 1, 1),  # Flags
    (2, 1, 1),  # Rate
    (3, 4, 2),  # Channel (uint16 freq_mhz, uint16 flags)
    (4, 2, 2),  # FHSS
)


@dataclass(frozen=True)
class BeaconFrame:
    """Parsed passive 802.11 beacon or probe-response observation."""

    bssid: str
    ssid: str
    rssi_dbm: int
    freq_mhz: int | None
    timestamp: float


def _align_offset(offset: int, alignment: int) -> int:
    if alignment <= 1:
        return offset
    rem = offset % alignment
    return offset if rem == 0 else offset + (alignment - rem)


def parse_radiotap_beacon(packet: bytes, now: float) -> BeaconFrame | None:
    """
    Parse a raw Linux AF_PACKET 802.11 frame prefixed with a Radiotap header.

    Returns a BeaconFrame for Management Beacon (subtype 8) or Probe Response (subtype 5)
    frames that carry a valid Radiotap dBm Antenna Signal field; returns None otherwise.
    """
    pkt_len = len(packet)
    if pkt_len < 8:
        return None

    version, _pad, rt_len = struct.unpack_from("<BBH", packet, 0)
    if version != 0 or rt_len < 8 or rt_len + 36 > pkt_len:
        return None

    # Walk chained 32-bit it_present bitmasks (bit 31 signals an extension word)
    present_words: list[int] = []
    pos = 4
    while True:
        if pos + 4 > rt_len:
            return None
        (word,) = struct.unpack_from("<I", packet, pos)
        present_words.append(word)
        pos += 4
        if not (word & 0x80000000):
            break

    first_present = present_words[0]
    if not (first_present & (1 << 5)):  # Bit 5 = dBm Antenna Signal
        return None

    freq_mhz: int | None = None
    for bit, size, align in RADIOTAP_PRE_SIGNAL_FIELDS:
        if first_present & (1 << bit):
            pos = _align_offset(pos, align)
            if pos + size > rt_len:
                return None
            if bit == 3:
                (freq_val, _flags) = struct.unpack_from("<HH", packet, pos)
                freq_mhz = int(freq_val)
            pos += size

    # Bit 5: signed int8 dBm Antenna Signal
    if pos + 1 > rt_len:
        return None
    (rssi_dbm,) = struct.unpack_from("<b", packet, pos)

    # IEEE 802.11 Management frame header starts at rt_len
    (fc,) = struct.unpack_from("<H", packet, rt_len)
    frame_type = (fc >> 2) & 0b11
    subtype = (fc >> 4) & 0b1111
    # Accept Management (0) Beacon (8) and Probe Response (5)
    if frame_type != 0 or subtype not in (5, 8):
        return None

    bssid_bytes = packet[rt_len + 16 : rt_len + 22]
    if len(bssid_bytes) != 6:
        return None
    bssid = ":".join(f"{b:02x}" for b in bssid_bytes)

    # Tagged Information Elements start after 24-byte MAC header + 12-byte fixed params
    ssid = "(hidden)"
    ie_pos = rt_len + 36
    while ie_pos + 2 <= pkt_len:
        tag_id = packet[ie_pos]
        tag_len = packet[ie_pos + 1]
        ie_pos += 2
        if ie_pos + tag_len > pkt_len:
            break
        if tag_id == 0:
            raw_ssid = packet[ie_pos : ie_pos + tag_len]
            if raw_ssid and any(b != 0 for b in raw_ssid):
                ssid = raw_ssid.decode("utf-8", errors="replace").strip() or "(hidden)"
            break
        ie_pos += tag_len

    return BeaconFrame(
        bssid=bssid,
        ssid=ssid,
        rssi_dbm=int(rssi_dbm),
        freq_mhz=freq_mhz,
        timestamp=now,
    )


class MonitorInterfaceGuard:
    """Context manager that switches a Linux Wi-Fi interface to monitor mode and restores managed mode."""

    def __init__(self, interface: str, channel: int) -> None:
        self.interface = validate_interface_name(interface)
        if not (1 <= channel <= 177):
            raise ValueError(f"Invalid 802.11 channel: {channel}")
        self.channel = channel
        self._ip_bin = shutil.which("ip") or "/usr/sbin/ip"
        self._iw_bin = shutil.which("iw") or "/usr/sbin/iw"
        self._entered = False

    def __enter__(self) -> MonitorInterfaceGuard:
        if not sys.platform.startswith("linux"):
            raise RuntimeError("Monitor-mode passive beacon sniffing is supported on Linux only.")
        if os.geteuid() != 0:
            raise RuntimeError(
                f"Monitor mode requires root privileges. Run: sudo ./sniff monitor --channel {self.channel}"
            )
        if not shutil.which("iw") or not shutil.which("ip"):
            raise RuntimeError("Monitor mode requires both `iw` and `ip` utilities.")

        subprocess.run([self._ip_bin, "link", "set", self.interface, "down"], check=True)
        subprocess.run([self._iw_bin, "dev", self.interface, "set", "type", "monitor"], check=True)
        subprocess.run([self._ip_bin, "link", "set", self.interface, "up"], check=True)
        subprocess.run(
            [self._iw_bin, "dev", self.interface, "set", "channel", str(self.channel)],
            check=True,
        )
        self._entered = True
        return self

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> None:
        if not self._entered:
            return
        # Best-effort guaranteed restoration to managed mode
        for cmd in (
            [self._ip_bin, "link", "set", self.interface, "down"],
            [self._iw_bin, "dev", self.interface, "set", "type", "managed"],
            [self._ip_bin, "link", "set", self.interface, "up"],
        ):
            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)


def run_monitor_beacon_sniffer(
    *,
    interface: str | None = None,
    channel: int = 7,
    duration_s: float = 0.0,
    max_routers: int = 15,
) -> int:
    """Capture passive ~10 Hz 802.11 beacons on `channel` and track per-router RSSI motion."""
    iface = interface
    if not iface:
        ifaces = discover_wireless_interfaces()
        if not ifaces:
            raise RuntimeError("No wireless interface found for monitor mode.")
        iface = ifaces[0]

    stop_requested = False

    def _on_signal(_sig: int, _frame: object) -> None:
        nonlocal stop_requested
        stop_requested = True

    signal.signal(signal.SIGINT, _on_signal)
    signal.signal(signal.SIGTERM, _on_signal)

    detectors: dict[str, AdaptiveMotionDetector] = {}
    start_ts = time.time()
    last_render = 0.0

    print(
        f"Switching {iface} to passive monitor mode on channel {channel} "
        "(Wi-Fi internet on this adapter will pause and auto-restore on exit)..."
    )

    with MonitorInterfaceGuard(iface, channel):
        sock = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(0x0003))
        sock.settimeout(0.4)
        try:
            sock.bind((iface, 0))
            while not stop_requested:
                now = time.time()
                if duration_s > 0 and (now - start_ts) >= duration_s:
                    break
                try:
                    raw_pkt = sock.recv(4096)
                except TimeoutError:
                    raw_pkt = b""

                if raw_pkt:
                    frame = parse_radiotap_beacon(raw_pkt, now)
                    if frame is not None:
                        det = detectors.get(frame.bssid)
                        if det is None and len(detectors) < max_routers:
                            det = AdaptiveMotionDetector(
                                sensor_id=frame.bssid,
                                label=frame.ssid,
                                kind="monitor_beacon",
                                profile=LAPTOP_PROFILE,
                            )
                            detectors[frame.bssid] = det
                        if det is not None:
                            det.update(
                                float(frame.rssi_dbm),
                                now,
                                bssid=frame.bssid,
                                ssid=frame.ssid,
                                freq_mhz=frame.freq_mhz,
                            )

                if now - last_render >= 0.5:
                    last_render = now
                    _print_monitor_table(iface, channel, now - start_ts, detectors)
        finally:
            sock.close()

    print(f"\nRestored {iface} back to managed mode. Tracked {len(detectors)} router(s).")
    return 0


def _print_monitor_table(
    iface: str,
    channel: int,
    elapsed: float,
    detectors: dict[str, AdaptiveMotionDetector],
) -> None:
    if sys.stdout.isatty():
        print("\033[2J\033[H", end="")
    print(f"Sniff Sniff Passive Monitor Mode  |  {iface} Ch {channel}  |  elapsed: {elapsed:5.1f}s")
    print("=" * 84)
    print(f"{'SSID':<22} {'BSSID':<19} {'RSSI':>7} {'Base':>7} {'Delta':>6} {'Beacons':>8}  State")
    print("-" * 84)
    ordered = sorted(
        detectors.values(),
        key=lambda d: d.snapshot.rssi if d.snapshot.rssi is not None else -120.0,
        reverse=True,
    )
    for det in ordered:
        s = det.snapshot
        rssi_s = f"{s.rssi:5.0f}dB" if s.rssi is not None else "    --"
        base_s = f"{s.baseline:5.0f}dB" if s.baseline is not None else "    --"
        delta_s = f"{s.delta:5.1f}" if s.delta is not None else "   --"
        print(
            f"{(s.ssid or s.label)[:22]:<22} {s.bssid:<19} {rssi_s:>7} {base_s:>7} {delta_s:>6} {s.samples_seen:>8}  {s.state}"
        )
    print("-" * 84)
    print("Press Ctrl+C to stop and auto-restore managed Wi-Fi.", flush=True)
