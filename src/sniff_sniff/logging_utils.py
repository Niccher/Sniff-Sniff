"""Rich, accessible, color-coded terminal, rotating-file, JSONL, and in-app ring-buffer logging."""

from __future__ import annotations

import json
import logging
import os
import sys
import threading
from collections import deque
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

# Custom level between INFO (20) and WARNING (30) for RF motion transitions
MOTION_LEVEL = 25
logging.addLevelName(MOTION_LEVEL, "MOTION")

ANSI_RESET = "\033[0m"
ANSI_DIM = "\033[2m"
ANSI_BOLD = "\033[1m"
ANSI_CYAN = "\033[36m"
ANSI_GREEN = "\033[32m"
ANSI_YELLOW = "\033[33m"
ANSI_RED = "\033[31m"
ANSI_MAGENTA = "\033[35m"

LEVEL_BADGES: dict[int, tuple[str, str]] = {
    logging.DEBUG: ("[DEBUG  ]", ANSI_DIM),
    logging.INFO: ("[INFO   ]", ANSI_CYAN),
    MOTION_LEVEL: ("[MOTION!]", f"{ANSI_BOLD}{ANSI_RED}"),
    logging.WARNING: ("[WARN   ]", ANSI_YELLOW),
    logging.ERROR: ("[ERROR  ]", f"{ANSI_BOLD}{ANSI_RED}"),
    logging.CRITICAL: ("[CRIT   ]", f"{ANSI_BOLD}{ANSI_MAGENTA}"),
}


def should_use_color(
    stream: Any,
    *,
    no_color: bool = False,
    force_color: bool = False,
) -> bool:
    """Honor explicit flags, `NO_COLOR` standard, and TTY detection."""
    if no_color:
        return False
    if force_color:
        return True
    if os.environ.get("NO_COLOR", "") != "":
        return False
    return bool(hasattr(stream, "isatty") and stream.isatty())


class ColorTerminalFormatter(logging.Formatter):
    """Human-friendly wall-clock formatter pairing explicit text badges with optional ANSI color."""

    def __init__(self, *, use_color: bool = True, full_date: bool = False) -> None:
        super().__init__()
        self.use_color = use_color
        self.full_date = full_date

    def format(self, record: logging.LogRecord) -> str:
        dt = datetime.fromtimestamp(record.created)
        ts = dt.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3] if self.full_date else dt.strftime("%H:%M:%S.%f")[:-3]
        badge, color = LEVEL_BADGES.get(record.levelno, (f"[{record.levelname:<7}]", ANSI_CYAN))
        comp = record.name.removeprefix("sniff_sniff.") or "core"
        msg = record.getMessage()

        if not self.use_color:
            return f"{ts} {badge} {comp:<14} | {msg}"
        return (
            f"{ANSI_DIM}{ts}{ANSI_RESET} "
            f"{color}{badge}{ANSI_RESET} "
            f"{ANSI_DIM}{comp:<14}{ANSI_RESET} │ {msg}"
        )


class JsonLinesFormatter(logging.Formatter):
    """Machine-readable JSON Lines (JSONL) formatter for piping, jq, or log aggregators."""

    def format(self, record: logging.LogRecord) -> str:
        dt = datetime.fromtimestamp(record.created)
        payload: dict[str, Any] = {
            "ts": dt.isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "component": record.name.removeprefix("sniff_sniff.") or "core",
            "message": record.getMessage(),
        }
        return json.dumps(payload)


class RingBufferLogHandler(logging.Handler):
    """Thread-safe bounded in-memory log buffer feeding the Web UI `GET /api/logs` endpoint."""

    def __init__(self, maxlen: int = 250) -> None:
        super().__init__()
        self._lock = threading.Lock()
        self._entries: deque[dict[str, Any]] = deque(maxlen=maxlen)

    def emit(self, record: logging.LogRecord) -> None:
        dt = datetime.fromtimestamp(record.created)
        entry = {
            "ts": dt.strftime("%H:%M:%S.%f")[:-3],
            "iso": dt.isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "component": record.name.removeprefix("sniff_sniff.") or "core",
            "message": record.getMessage(),
        }
        with self._lock:
            self._entries.append(entry)

    def get_entries(self, *, level: str | None = None, limit: int = 120) -> list[dict[str, Any]]:
        lvl = (level or "").strip().upper()
        with self._lock:
            items = list(self._entries)
        if lvl and lvl != "ALL":
            items = [e for e in items if e["level"] == lvl]
        return items[-max(1, min(limit, 250)) :]

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()


_RING_HANDLER = RingBufferLogHandler(maxlen=250)


def get_ring_buffer() -> RingBufferLogHandler:
    """Return the global in-app log ring buffer."""
    return _RING_HANDLER


def get_logger(component: str) -> logging.Logger:
    """Return a namespaced child logger under `sniff_sniff`."""
    return logging.getLogger(f"sniff_sniff.{component}")


def log_motion(logger: logging.Logger, message: str) -> None:
    """Emit a highlighted RF MOTION log entry."""
    logger.log(MOTION_LEVEL, message)


def configure_logging(
    *,
    level: str = "info",
    log_dir: Path | None = None,
    enable_file: bool = False,
    json_output: bool = False,
    no_color: bool = False,
    force_color: bool = False,
    stream: Any = None,
) -> logging.Logger:
    """Configure console, optional rotating file, and in-app ring-buffer logging."""
    level_map = {
        "debug": logging.DEBUG,
        "info": logging.INFO,
        "motion": MOTION_LEVEL,
        "warning": logging.WARNING,
        "warn": logging.WARNING,
        "error": logging.ERROR,
    }
    numeric_level = level_map.get(level.strip().lower(), logging.INFO)

    root_logger = logging.getLogger("sniff_sniff")
    root_logger.setLevel(numeric_level)
    root_logger.propagate = False

    # Clear previously attached handlers (except keep ring buffer history intact)
    for h in list(root_logger.handlers):
        root_logger.removeHandler(h)
        if h is not _RING_HANDLER:
            try:
                h.close()
            except Exception:
                pass

    target_stream = sys.stdout if stream is None else stream
    console_handler = logging.StreamHandler(target_stream)
    console_handler.setLevel(numeric_level)
    if json_output:
        console_handler.setFormatter(JsonLinesFormatter())
    else:
        use_color = should_use_color(target_stream, no_color=no_color, force_color=force_color)
        console_handler.setFormatter(ColorTerminalFormatter(use_color=use_color))
    root_logger.addHandler(console_handler)

    _RING_HANDLER.setLevel(logging.DEBUG)
    root_logger.addHandler(_RING_HANDLER)

    if enable_file and log_dir is not None:
        try:
            log_dir.mkdir(parents=True, exist_ok=True)
            log_file = log_dir / ("sniff_app.jsonl" if json_output else "sniff_app.log")
            file_handler = RotatingFileHandler(
                log_file, maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8"
            )
            file_handler.setLevel(numeric_level)
            file_handler.setFormatter(
                JsonLinesFormatter() if json_output else ColorTerminalFormatter(use_color=False, full_date=True)
            )
            root_logger.addHandler(file_handler)
        except Exception:
            pass

    return root_logger
