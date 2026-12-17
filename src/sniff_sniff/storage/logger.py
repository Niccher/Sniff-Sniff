"""Rotating CSV session logger and path-safe session reader."""

from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import IO, Any

from sniff_sniff.dsp.fusion import RoomSnapshot

SAFE_CSV_NAME_RE = re.compile(r"^[A-Za-z0-9_.-]+\.csv$")


@dataclass(frozen=True)
class SessionSummary:
    """Metadata summary for one saved CSV log."""

    filename: str
    size_bytes: int
    modified_iso: str
    sensor_ids: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "filename": self.filename,
            "size_bytes": self.size_bytes,
            "modified_iso": self.modified_iso,
            "sensor_ids": self.sensor_ids,
        }


def resolve_safe_session_path(log_dir: Path, filename: str) -> Path:
    """Validate a CSV filename and ensure it resolves strictly inside `log_dir`."""
    if not SAFE_CSV_NAME_RE.match(filename):
        raise ValueError(f"Unsafe session filename: {filename!r}")
    root = log_dir.resolve()
    target = (root / filename).resolve()
    if target.parent != root:
        raise ValueError(f"Path traversal blocked for: {filename!r}")
    return target


def _extract_sensor_ids_from_header(csv_path: Path) -> list[str]:
    try:
        with csv_path.open("r", encoding="utf-8", newline="") as fh:
            header = next(csv.reader(fh), [])
        return [col[: -len("_rssi")] for col in header if col.endswith("_rssi")]
    except Exception:
        return []


def list_sessions(log_dir: Path) -> list[SessionSummary]:
    """List saved CSV sessions in reverse chronological order."""
    if not log_dir.is_dir():
        return []
    summaries: list[SessionSummary] = []
    for path in sorted(log_dir.glob("*.csv"), key=lambda p: p.stat().st_mtime, reverse=True):
        if not SAFE_CSV_NAME_RE.match(path.name):
            continue
        st = path.stat()
        summaries.append(
            SessionSummary(
                filename=path.name,
                size_bytes=st.st_size,
                modified_iso=datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
                sensor_ids=_extract_sensor_ids_from_header(path),
            )
        )
    return summaries


def load_session_series(log_dir: Path, filename: str, *, max_points: int = 2000) -> dict[str, Any]:
    """Load a saved CSV session into JSON-ready chart series for the web dashboard."""
    path = resolve_safe_session_path(log_dir, filename)
    if not path.is_file():
        raise FileNotFoundError(filename)

    sensor_ids = _extract_sensor_ids_from_header(path)
    points: list[dict[str, Any]] = []

    with path.open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))

    step = max(1, len(rows) // max_points) if len(rows) > max_points else 1
    for row in rows[::step]:
        entry: dict[str, Any] = {
            "timestamp": row.get("timestamp", ""),
            "elapsed_s": _parse_float(row.get("elapsed_s")),
            "sensors": {},
        }
        for sid in sensor_ids:
            entry["sensors"][sid] = {
                "rssi": _parse_float(row.get(f"{sid}_rssi")),
                "baseline": _parse_float(row.get(f"{sid}_baseline")),
                "delta": _parse_float(row.get(f"{sid}_delta")),
                "std": _parse_float(row.get(f"{sid}_std")),
                "state": row.get(f"{sid}_state", ""),
            }
        points.append(entry)

    return {
        "filename": path.name,
        "total_rows": len(rows),
        "sensor_ids": sensor_ids,
        "points": points,
    }


def _parse_float(raw: str | None) -> float | None:
    if not raw or not raw.strip():
        return None
    try:
        return float(raw)
    except ValueError:
        return None


class SessionLogger:
    """Writes RoomSnapshots to a timestamped CSV file with size-based rotation."""

    def __init__(
        self,
        log_dir: Path,
        sensor_ids: list[str],
        *,
        enabled: bool = True,
        max_bytes: int = 10 * 1024 * 1024,
        mode: str = "auto",
    ) -> None:
        self.log_dir = log_dir
        self.sensor_ids = list(sensor_ids)
        self.enabled = enabled
        self.max_bytes = max(1024, max_bytes)
        self.mode = mode
        self._part = 0
        self._base_stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self._fh: IO[str] | None = None
        self._writer: csv.writer | None = None
        self.current_path: Path | None = None
        self.rows_written = 0

        if self.enabled:
            self.log_dir.mkdir(parents=True, exist_ok=True)
            self._open_new_file()

    def _build_header(self) -> list[str]:
        cols = ["timestamp", "elapsed_s", "room_state", "intensity"]
        for sid in self.sensor_ids:
            cols.extend(
                [
                    f"{sid}_rssi",
                    f"{sid}_baseline",
                    f"{sid}_delta",
                    f"{sid}_std",
                    f"{sid}_state",
                ]
            )
        return cols

    def _open_new_file(self) -> None:
        self.close()
        suffix = "" if self._part == 0 else f"_part{self._part}"
        self._part += 1
        path = self.log_dir / f"rssi_{self._base_stamp}{suffix}.csv"
        self._fh = path.open("w", encoding="utf-8", newline="")
        self._writer = csv.writer(self._fh)
        self._writer.writerow(self._build_header())
        self._fh.flush()
        self.current_path = path

        # Sidecar metadata JSON for the initial file
        if self._part == 1:
            meta_path = self.log_dir / f"rssi_{self._base_stamp}.meta.json"
            meta = {
                "created_at": datetime.now().isoformat(timespec="seconds"),
                "mode": self.mode,
                "sensor_ids": self.sensor_ids,
                "csv_file": path.name,
            }
            try:
                meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
            except Exception:
                pass

    def update_sensors(self, sensor_ids: list[str]) -> None:
        """Roll to a new CSV part file when a sensor is hot-attached mid-session."""
        updated = list(sensor_ids)
        if updated == self.sensor_ids:
            return
        self.sensor_ids = updated
        if self.enabled:
            self._open_new_file()

    def write(self, snapshot: RoomSnapshot) -> None:
        if not self.enabled or not self._writer or not self._fh:
            return

        if self._fh.tell() >= self.max_bytes:
            self._open_new_file()

        by_id = {s["sensor_id"]: s for s in snapshot.sensors}
        row: list[str] = [
            snapshot.timestamp,
            f"{snapshot.elapsed_s:.2f}",
            snapshot.room_state,
            str(snapshot.intensity),
        ]
        for sid in self.sensor_ids:
            s = by_id.get(sid)
            if not s:
                row.extend(["", "", "", "", ""])
            else:
                row.extend(
                    [
                        "" if s["rssi"] is None else f"{s['rssi']:.1f}",
                        "" if s["baseline"] is None else f"{s['baseline']:.1f}",
                        "" if s["delta"] is None else f"{s['delta']:.2f}",
                        "" if s["std"] is None else f"{s['std']:.2f}",
                        str(s["state"]),
                    ]
                )

        self._writer.writerow(row)
        self._fh.flush()
        self.rows_written += 1

    def close(self) -> None:
        if self._fh:
            try:
                self._fh.close()
            except Exception:
                pass
            self._fh = None
            self._writer = None
