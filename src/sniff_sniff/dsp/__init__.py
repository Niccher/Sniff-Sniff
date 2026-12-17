"""Digital signal processing and multi-sensor fusion for RSSI motion sensing."""

from __future__ import annotations

from sniff_sniff.dsp.detector import AdaptiveMotionDetector, DetectorSnapshot
from sniff_sniff.dsp.fusion import MotionEvent, RoomFusionEngine, RoomSnapshot

__all__ = [
    "AdaptiveMotionDetector",
    "DetectorSnapshot",
    "MotionEvent",
    "RoomFusionEngine",
    "RoomSnapshot",
]
