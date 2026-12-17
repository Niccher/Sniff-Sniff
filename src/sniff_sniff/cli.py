"""Command-line entry point for Sniff Sniff (`run`, `cli`, `doctor`, `scan`, `replay`)."""

from __future__ import annotations

import argparse
import json
import math
import signal
import sys
import time
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from sniff_sniff import __version__
from sniff_sniff.config import AppConfig, RunMode
from sniff_sniff.doctor import format_doctor_report, run_doctor
from sniff_sniff.dsp.fusion import RoomSnapshot
from sniff_sniff.installer import (
    build_portable_pyz,
    build_release_artifacts,
    install_service,
    uninstall_service,
)
from sniff_sniff.logging_utils import configure_logging, format_session_summary, should_use_color
from sniff_sniff.runtime import MonitoringRuntime
from sniff_sniff.sensors.adb_discover import discover_lan_adb_devices, parse_port_list
from sniff_sniff.sensors.android_adb import discover_online_adb_targets
from sniff_sniff.sensors.monitor_beacon import run_monitor_beacon_sniffer
from sniff_sniff.sensors.scanner import AccessPoint, scan_android_aps, scan_laptop_aps
from sniff_sniff.web.server import serve_dashboard

SPARK_CHARS = "▁▂▃▄▅▆▇█"
ANSI_RESET = "\033[0m"
ANSI_BOLD = "\033[1m"
ANSI_DIM = "\033[2m"
ANSI_GREEN = "\033[32m"
ANSI_YELLOW = "\033[33m"
ANSI_RED = "\033[31m"
ANSI_CYAN = "\033[36m"


def _make_sparkline(values: Sequence[float], width: int = 24) -> str:
    if not values:
        return " " * width
    data = list(values)[-width:]
    lo, hi = min(data), max(data)
    span = max(hi - lo, 4.0)
    mid = (hi + lo) / 2.0
    lo = mid - span / 2.0
    chars: list[str] = []
    for val in data:
        idx = int(round((val - lo) / span * (len(SPARK_CHARS) - 1)))
        idx = max(0, min(len(SPARK_CHARS) - 1, idx))
        chars.append(SPARK_CHARS[idx])
    return "".join(chars).rjust(width)


def _fmt(val: float | None, suffix: str = "") -> str:
    if val is None or math.isnan(val):
        return f"{'--':>7}"
    return f"{val:6.1f}{suffix}"


def _color_state(state: str, use_color: bool) -> str:
    padded = f"{state:<11}"
    if not use_color:
        return padded
    if state == "MOTION":
        return f"{ANSI_BOLD}{ANSI_RED}{padded}{ANSI_RESET}"
    if state == "STILL":
        return f"{ANSI_GREEN}{padded}{ANSI_RESET}"
    if state == "CALIBRATING":
        return f"{ANSI_YELLOW}{padded}{ANSI_RESET}"
    return f"{ANSI_DIM}{padded}{ANSI_RESET}"


def _intensity_bar(intensity: int, width: int = 12) -> str:
    filled = max(0, min(width, int(round((intensity / 100.0) * width))))
    return f"[{'█' * filled}{'░' * (width - filled)}] {intensity:3d}%"


def _render_terminal_frame(
    runtime: MonitoringRuntime,
    snap: RoomSnapshot,
    *,
    use_color: bool,
    clear_screen: bool,
) -> str:
    lines: list[str] = []
    if clear_screen:
        lines.append("\033[2J\033[H")

    wall = datetime.now().strftime("%H:%M:%S")
    log_name = runtime.logger.current_path.name if runtime.logger.current_path else "off"
    header = (
        f"{wall}  Sniff Sniff [{runtime.effective_mode.upper()}]  |  "
        f"elapsed: {snap.elapsed_s:5.1f}s  |  {_intensity_bar(snap.intensity)}  |  log: {log_name}"
    )
    lines.append(f"{ANSI_BOLD}{ANSI_CYAN}{header}{ANSI_RESET}" if use_color else header)
    lines.append("=" * 92)
    lines.append(
        f"{'Sensor':<22} {'RSSI':>8} {'Base':>8} {'Delta':>7} {'Jitter':>7}  {'State':<11}  Trend"
    )
    lines.append("-" * 92)

    for det in runtime.fusion.detectors:
        s = det.snapshot
        spark = _make_sparkline(list(s.history), width=22)
        lines.append(
            f"{s.label[:22]:<22} "
            f"{_fmt(s.rssi, 'dB'):>8} "
            f"{_fmt(s.baseline, 'dB'):>8} "
            f"{_fmt(s.delta):>7} "
            f"{_fmt(s.std):>7}  "
            f"{_color_state(s.state, use_color)}  [{spark}]"
        )
        if s.error:
            lines.append(f"  └─ {s.error}")

    lines.append("-" * 92)
    if snap.active_motion_paths:
        banner = f">>> [MOTION!] DETECTED: {', '.join(snap.active_motion_paths)} <<<"
        lines.append(f"{ANSI_BOLD}{ANSI_RED}{banner}{ANSI_RESET}" if use_color else banner)
    elif snap.room_state == "CALIBRATING":
        lines.append("[CALIBRATING] Learning resting baseline… keep still for a few seconds.")
    else:
        lines.append("[STILL] Room appears calm. Walk between your router and receiver to test.")

    recent_events = runtime.fusion.events[-4:]
    if recent_events:
        lines.append("-" * 92)
        lines.append("Recent Events:")
        for ev in recent_events:
            t_short = ev.timestamp.split("T")[-1]
            tag = f"[{ev.kind}]"
            if use_color and ev.kind == "MOTION_START":
                tag = f"{ANSI_BOLD}{ANSI_RED}{tag}{ANSI_RESET}"
            elif use_color and ev.kind == "MOTION_END":
                tag = f"{ANSI_GREEN}{tag}{ANSI_RESET}"
            elif use_color:
                tag = f"{ANSI_CYAN}{tag}{ANSI_RESET}"
            lines.append(f"  {t_short} {tag} {ev.message}")

    lines.append("Press Ctrl+C to stop.")
    return "\n".join(lines)


def _format_plain_line(snap: RoomSnapshot, *, use_color: bool = False) -> str:
    wall = datetime.now().strftime("%H:%M:%S")
    room_badge = f"[{snap.room_state:<17}]"
    if use_color:
        if "MOTION" in snap.room_state:
            room_badge = f"{ANSI_BOLD}{ANSI_RED}{room_badge}{ANSI_RESET}"
        elif snap.room_state == "STILL":
            room_badge = f"{ANSI_GREEN}{room_badge}{ANSI_RESET}"
        elif snap.room_state == "CALIBRATING":
            room_badge = f"{ANSI_YELLOW}{room_badge}{ANSI_RESET}"
    parts = [f"{wall} (+{snap.elapsed_s:5.1f}s) {room_badge}"]
    for s in snap.sensors:
        parts.append(
            f"{s['sensor_id']}: {_fmt(s['rssi'], 'dB')} "
            f"(base {_fmt(s['baseline'])}, Δ{_fmt(s['delta'])}, σ{_fmt(s['std'])}) {_color_state(str(s['state']), use_color)}"
        )
    return " | ".join(parts)


def _run_terminal_loop(
    runtime: MonitoringRuntime,
    *,
    duration_s: float,
    no_clear: bool,
    json_lines: bool = False,
) -> int:
    def _on_sig(_sig: int, _frame: object) -> None:
        runtime.stop_event.set()

    signal.signal(signal.SIGINT, _on_sig)
    signal.signal(signal.SIGTERM, _on_sig)

    use_color = should_use_color(
        sys.stdout,
        no_color=runtime.config.no_color,
        force_color=runtime.config.force_color,
    )

    for note in runtime.startup_notes:
        print(f"[INFO] {note}")

    is_tty = sys.stdout.isatty()
    clear_screen = is_tty and not no_clear and not json_lines
    runtime.start_sensors()
    start = time.time()

    try:
        while not runtime.stop_event.is_set():
            snap = runtime.tick()
            if json_lines:
                print(json.dumps(snap.to_dict()), flush=True)
            elif clear_screen:
                print(
                    _render_terminal_frame(runtime, snap, use_color=use_color, clear_screen=True),
                    flush=True,
                )
            else:
                print(_format_plain_line(snap, use_color=use_color), flush=True)

            if duration_s > 0 and snap.elapsed_s >= duration_s:
                break
            if runtime._replay_sensors and all(r.finished for r in runtime._replay_sensors):
                break
            runtime.stop_event.wait(runtime.config.interval_s)
    finally:
        runtime.stop()

    if not json_lines:
        summary = runtime.build_session_summary(endpoint_label="Terminal CLI")
        print(format_session_summary(summary, use_color=use_color))
    return 0


def _add_common_sensor_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--mode",
        choices=("auto", "laptop", "phone", "hybrid"),
        default="auto",
        help="Operating mode: standalone `laptop`, standalone `phone`, dual `hybrid`, or `auto` (default: auto)",
    )
    parser.add_argument("--interface", default=None, help="Linux Wi-Fi interface (auto-detected if omitted)")
    parser.add_argument(
        "--adb-target",
        action="append",
        default=[],
        help="ADB serial or ip:port (repeatable for multiple phones)",
    )
    parser.add_argument("--adb-all", action="store_true", help="Attach all online ADB devices")
    parser.add_argument(
        "--no-adb-discover",
        action="store_true",
        help="Disable automatic LAN /24 TCP:5555 ADB discovery when no phone is connected",
    )
    parser.add_argument(
        "--adb-ports",
        default="5555",
        help="Comma-separated TCP ports probed during LAN ADB discovery (default: 5555)",
    )
    parser.add_argument("--interval", type=float, default=0.30, help="Sample interval in seconds (default: 0.30)")
    parser.add_argument("--delta-thresh", type=float, default=None, help="Override Δ threshold (dB)")
    parser.add_argument("--std-thresh", type=float, default=None, help="Override jitter σ threshold (dB)")
    parser.add_argument("--log-dir", type=Path, default=Path("logs"), help="Directory for CSV logs (default: logs)")
    parser.add_argument("--no-log", action="store_true", help="Disable CSV logging")
    parser.add_argument("--no-ping", action="store_true", help="Disable lightweight router keepalive pings")
    parser.add_argument("--notify", action="store_true", help="Send desktop notifications via `notify-send` on motion")
    parser.add_argument("--webhook", default=None, help="Optional http(s) webhook URL notified on motion")
    parser.add_argument(
        "--alert-cooldown",
        type=float,
        default=15.0,
        help="Minimum seconds between desktop/webhook alerts (default: 15.0)",
    )
    parser.add_argument(
        "--log-level",
        choices=("debug", "info", "warning", "error"),
        default="info",
        help="Application log verbosity (default: info)",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="Shortcut for --log-level debug")
    parser.add_argument("-q", "--quiet", action="store_true", help="Shortcut for --log-level warning")
    parser.add_argument("--log-json", action="store_true", help="Emit structured JSON Lines (JSONL) logs")
    parser.add_argument("--log-http", action="store_true", help="Log incoming HTTP/SSE requests")
    parser.add_argument("--no-color", action="store_true", help="Disable ANSI terminal colors (also honors NO_COLOR)")
    parser.add_argument("--force-color", action="store_true", help="Force ANSI terminal colors even when piped")
    parser.add_argument("--esp32-udp", type=int, default=None, help="Listen for ESP32-S3 CSI frames on UDP port (e.g. 5566)")
    parser.add_argument("--esp32-serial", default=None, help="Read ESP32-S3 CSI frames from serial port (e.g. /dev/ttyUSB0)")
    parser.add_argument(
        "--occupancy-hold",
        type=float,
        default=120.0,
        help="Seconds to hold 'Occupied / Quiet' after motion before showing 'Clear / Likely Empty' (default: 120)",
    )


def _config_from_args(args: argparse.Namespace) -> AppConfig:
    mode: RunMode = args.mode
    log_level = str(getattr(args, "log_level", "info"))
    if getattr(args, "verbose", False):
        log_level = "debug"
    elif getattr(args, "quiet", False):
        log_level = "warning"
    return AppConfig(
        mode=mode,
        interface=args.interface,
        adb_targets=list(args.adb_target),
        adb_all=bool(args.adb_all),
        adb_discover=not bool(getattr(args, "no_adb_discover", False)),
        adb_ports=parse_port_list(str(getattr(args, "adb_ports", "5555"))),
        interval_s=args.interval,
        host=getattr(args, "host", None),
        port=getattr(args, "port", 8765),
        lan=bool(getattr(args, "lan", False)),
        log_dir=args.log_dir,
        enable_logging=not bool(args.no_log),
        enable_ping=not bool(args.no_ping),
        delta_enter=args.delta_thresh,
        std_enter=args.std_thresh,
        duration_s=float(getattr(args, "duration", 0.0)),
        no_clear=bool(getattr(args, "no_clear", False)),
        notify_desktop=bool(getattr(args, "notify", False)),
        webhook_url=getattr(args, "webhook", None),
        alert_cooldown_s=float(getattr(args, "alert_cooldown", 15.0)),
        log_level=log_level,
        log_json=bool(getattr(args, "log_json", False)),
        log_http=bool(getattr(args, "log_http", False)),
        no_color=bool(getattr(args, "no_color", False)),
        force_color=bool(getattr(args, "force_color", False)),
        esp32_udp_port=getattr(args, "esp32_udp", None),
        esp32_serial=getattr(args, "esp32_serial", None),
        occupancy_hold_s=float(getattr(args, "occupancy_hold", 120.0)),
    )


def _format_ap_table(aps: list[AccessPoint]) -> str:
    if not aps:
        return "No nearby Wi-Fi access points found."
    lines = [
        f"{'Source':<22} {'RSSI':>6} {'Freq':>6} {'BSSID':<19} {'SSID':<24} Security",
        "-" * 96,
    ]
    for ap in aps:
        lines.append(
            f"{ap.source[:22]:<22} {ap.rssi_dbm:>4}dB {ap.freq_mhz:>5}M {ap.bssid:<19} {ap.ssid[:24]:<24} {ap.security}"
        )
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sniff-sniff",
        description="Local-first Wi-Fi RSSI motion monitor and live web dashboard (Linux laptop + Android ADB).",
    )
    parser.add_argument("--version", action="version", version=f"sniff-sniff {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    # doctor
    p_doc = sub.add_parser("doctor", help="Inspect Wi-Fi hardware, ADB devices, LAN IP, and readiness")
    p_doc.add_argument("--interface", default=None, help="Preferred wireless interface")
    p_doc.add_argument("--port", type=int, default=8765, help="Web dashboard port for URL/firewall hints")

    # run (web dashboard)
    p_run = sub.add_parser("run", help="Start live local web dashboard for laptop and/or phone browsers")
    _add_common_sensor_args(p_run)
    p_run.add_argument("--host", default=None, help="Explicit bind address (default: 127.0.0.1 in laptop mode, 0.0.0.0 with --lan or hybrid)")
    p_run.add_argument("--port", type=int, default=8765, help="HTTP port (default: 8765)")
    p_run.add_argument("--lan", action="store_true", help="Bind 0.0.0.0 so phones on the LAN can open the dashboard")
    p_run.add_argument("--open", action="store_true", help="Automatically open the dashboard in your default browser")

    # cli (terminal monitor)
    p_cli = sub.add_parser("cli", help="Run live terminal dashboard (no web server)")
    _add_common_sensor_args(p_cli)
    p_cli.add_argument("--duration", type=float, default=0.0, help="Auto-stop after N seconds (0 = until Ctrl+C)")
    p_cli.add_argument("--no-clear", action="store_true", help="Stream plain lines without clearing screen")

    # scan (nearby APs)
    p_scan = sub.add_parser("scan", help="Scan nearby Wi-Fi APs using laptop and/or connected Android phone")
    p_scan.add_argument("--source", choices=("auto", "laptop", "phone", "both"), default="auto")
    p_scan.add_argument("--interface", default=None, help="Linux Wi-Fi interface")
    p_scan.add_argument("--adb-target", default=None, help="ADB serial or ip:port")
    p_scan.add_argument("--limit", type=int, default=25, help="Max AP rows to print (default: 25)")

    # find-phone (LAN ADB discovery helper)
    p_fp = sub.add_parser("find-phone", help="Scan the local /24 subnet for TCP ADB phones and connect")
    p_fp.add_argument("--interface", default=None, help="Preferred network interface")
    p_fp.add_argument("--ports", default="5555", help="Comma-separated ADB TCP ports (default: 5555)")

    # monitor (sudo passive 802.11 Radiotap beacon sniffer)
    p_mon = sub.add_parser(
        "monitor",
        help="(sudo, Linux) Passive 10 Hz 802.11 Radiotap beacon sniffer across unconnected routers",
    )
    p_mon.add_argument("--interface", default=None, help="Wireless interface (e.g. wlp2s0 or USB dongle)")
    p_mon.add_argument("-c", "--channel", type=int, default=7, help="802.11 channel to listen on (default: 7)")
    p_mon.add_argument("--duration", type=float, default=0.0, help="Auto-stop after N seconds (0 = until Ctrl+C)")
    p_mon.add_argument("--max-routers", type=int, default=15, help="Max routers tracked simultaneously (default: 15)")

    # install-service (Linux .desktop + user systemd service)
    p_ins = sub.add_parser(
        "install-service",
        help="Install Linux desktop app launcher (.desktop) and/or user systemd background service",
    )
    p_ins.add_argument("--desktop", action="store_true", help="Install ~/.local/share/applications/sniff-sniff.desktop")
    p_ins.add_argument("--systemd", action="store_true", help="Install and enable ~/.config/systemd/user/sniff-sniff.service")
    p_ins.add_argument("--port", type=int, default=8765, help="Dashboard port (default: 8765)")
    p_ins.add_argument("--mode", choices=("auto", "laptop", "phone", "hybrid"), default="auto")
    p_ins.add_argument("--dry-run", action="store_true", help="Preview generated files without writing")

    # uninstall-service
    p_unins = sub.add_parser("uninstall-service", help="Remove installed .desktop launcher and user systemd service")
    p_unins.add_argument("--desktop-only", action="store_true")
    p_unins.add_argument("--systemd-only", action="store_true")

    # build-pyz (single-file portable zipapp)
    p_pyz = sub.add_parser("build-pyz", help="Build a standalone single-file portable dist/sniff-sniff.pyz zipapp")
    p_pyz.add_argument("-o", "--output", type=Path, default=None, help="Output .pyz file path")

    # build-release (versioned downloadable release artifacts + SHA256SUMS.txt)
    p_rel = sub.add_parser(
        "build-release",
        help="Build versioned downloadable release bundles (.pyz, .tar.gz, .zip) and SHA256SUMS.txt",
    )
    p_rel.add_argument("-o", "--output-dir", type=Path, default=None, help="Output directory (default: dist/)")

    # replay
    p_rep = sub.add_parser("replay", help="Replay a recorded CSV log through the DSP detector (CLI or Web)")
    p_rep.add_argument("csv_file", type=Path, help="Path to a recorded CSV file")
    p_rep.add_argument("--speed", type=float, default=2.0, help="Playback speed multiplier (default: 2.0)")
    p_rep.add_argument("--loop", action="store_true", help="Loop playback continuously")
    p_rep.add_argument("--web", action="store_true", help="Serve replay on the web dashboard instead of terminal")
    p_rep.add_argument("--host", default="127.0.0.1", help="Web host when --web is set (default: 127.0.0.1)")
    p_rep.add_argument("--port", type=int, default=8765, help="Web port when --web is set (default: 8765)")
    p_rep.add_argument("--delta-thresh", type=float, default=None, help="Override Δ threshold (dB)")
    p_rep.add_argument("--std-thresh", type=float, default=None, help="Override jitter σ threshold (dB)")
    p_rep.add_argument("--no-clear", action="store_true", help="Stream plain lines in terminal replay")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "doctor":
            report = run_doctor(preferred_interface=args.interface)
            print(format_doctor_report(report, port=args.port))
            return 0 if report.laptop_mode_ready else 1

        if args.command == "scan":
            aps: list[AccessPoint] = []
            if args.source in ("auto", "laptop", "both"):
                aps.extend(scan_laptop_aps(args.interface))
            if args.source in ("auto", "phone", "both"):
                target = args.adb_target
                if not target:
                    online = discover_online_adb_targets()
                    target = online[0][0] if online else None
                if target:
                    aps.extend(scan_android_aps(target))
                elif args.source == "phone":
                    print("Error: No online ADB device found.", file=sys.stderr)
                    return 1
            print(_format_ap_table(aps[: args.limit]))
            return 0

        if args.command == "find-phone":
            ports = parse_port_list(args.ports)
            res = discover_lan_adb_devices(
                interface=args.interface,
                ports=ports,
                active_probe=True,
                skip_if_already_online=False,
            )
            if res.probed_subnet:
                print(f"Scanned {res.probed_subnet} on port(s) {', '.join(str(p) for p in ports)}")
            if res.newly_connected:
                print(f"Newly connected: {', '.join(res.newly_connected)}")
            if res.online_devices:
                print(f"Online ADB device(s) ({len(res.online_devices)}):")
                for serial, model in res.online_devices:
                    label = f" [{model.replace('_', ' ')}]" if model else ""
                    print(f"  - {serial}{label}")
                return 0
            print("No ADB devices found on USB or LAN.")
            return 1

        if args.command == "monitor":
            return run_monitor_beacon_sniffer(
                interface=args.interface,
                channel=args.channel,
                duration_s=args.duration,
                max_routers=args.max_routers,
            )

        if args.command == "install-service":
            do_desktop = args.desktop or (not args.desktop and not args.systemd)
            do_systemd = args.systemd
            res = install_service(
                desktop=do_desktop,
                systemd=do_systemd,
                port=args.port,
                mode=args.mode,
                dry_run=args.dry_run,
            )
            if args.dry_run:
                for path_str, content in res["previews"].items():
                    print(f"=== [DRY RUN] {path_str} ===\n{content}")
            else:
                for path_str in res["written"]:
                    print(f"Installed: {path_str}")
                for note in res["notes"]:
                    print(f"Note: {note}")
            return 0

        if args.command == "uninstall-service":
            removed = uninstall_service(
                desktop=not args.systemd_only,
                systemd=not args.desktop_only,
            )
            if removed:
                for p in removed:
                    print(f"Removed: {p}")
            else:
                print("No installed Sniff Sniff launcher or user service found.")
            return 0

        if args.command == "build-pyz":
            out_path = build_portable_pyz(output_path=args.output)
            size_kb = out_path.stat().st_size // 1024
            print(f"Built portable zipapp: {out_path} ({size_kb} KB)")
            print(f"Run anywhere with Python 3.12+: python3 {out_path}")
            return 0

        if args.command == "build-release":
            res = build_release_artifacts(output_dir=args.output_dir)
            print(f"Built Sniff Sniff {res['tag']} downloadable release artifacts in {res['output_dir']}:")
            for art in res["artifacts"]:
                size_kb = max(1, art["size_bytes"] // 1024)
                print(f"  • {art['name']:<38} {size_kb:>4} KB  sha256:{art['sha256'][:16]}...")
            print(f"  • SHA256SUMS.txt -> {res['checksums_file']}")
            return 0

        if args.command == "replay":
            if not args.csv_file.is_file():
                print(f"Error: CSV file not found: {args.csv_file}", file=sys.stderr)
                return 1
            cfg = AppConfig(
                mode="laptop",
                interval_s=max(0.03, 0.30 / max(0.1, args.speed)),
                enable_logging=False,
                delta_enter=args.delta_thresh,
                std_enter=args.std_thresh,
                host=args.host,
                port=args.port,
                log_dir=args.csv_file.parent,
            )
            runtime = MonitoringRuntime(
                cfg,
                replay_csv=args.csv_file,
                replay_speed=args.speed,
                replay_loop=args.loop,
            )
            if args.web:
                serve_dashboard(runtime, args.host, args.port)
                return 0
            return _run_terminal_loop(runtime, duration_s=0.0, no_clear=args.no_clear)

        cfg = _config_from_args(args)
        configure_logging(
            level=cfg.log_level,
            log_dir=cfg.log_dir,
            enable_file=cfg.enable_logging and args.command == "run",
            json_output=cfg.log_json,
            no_color=cfg.no_color,
            force_color=cfg.force_color,
        )
        runtime = MonitoringRuntime(cfg)

        if args.command == "run":
            bind_host = cfg.resolve_bind_host()
            serve_dashboard(runtime, bind_host, cfg.port, open_browser=bool(args.open))
            return 0

        if args.command == "cli":
            return _run_terminal_loop(
                runtime,
                duration_s=cfg.duration_s,
                no_clear=cfg.no_clear,
                json_lines=cfg.log_json,
            )

    except (RuntimeError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    return 0
