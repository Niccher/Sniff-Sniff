"""Debounced local desktop notifications and optional HTTP webhook alerts for RF motion."""

from __future__ import annotations

import json
import shutil
import subprocess
import threading
import time
import urllib.parse
import urllib.request
from typing import Any

from sniff_sniff.dsp.fusion import MotionEvent


def validate_webhook_url(url: str) -> str:
    """Validate that a webhook URL uses http:// or https:// with a non-empty host."""
    cleaned = url.strip()
    parsed = urllib.parse.urlparse(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"Webhook URL must be a valid http:// or https:// URL: {url!r}")
    return cleaned


class MotionNotifier:
    """Dispatches debounced desktop (`notify-send`) and/or webhook alerts on motion."""

    def __init__(
        self,
        *,
        desktop_enabled: bool = False,
        webhook_url: str | None = None,
        cooldown_s: float = 15.0,
    ) -> None:
        self.desktop_enabled = desktop_enabled
        self.webhook_url = validate_webhook_url(webhook_url) if webhook_url else None
        self.cooldown_s = max(1.0, float(cooldown_s))
        self._last_sent_at: float = 0.0
        self._lock = threading.Lock()
        self.sent_count = 0

    @property
    def active(self) -> bool:
        return self.desktop_enabled or bool(self.webhook_url)

    def should_dispatch(self, now: float) -> bool:
        """Return True if notifications are enabled and the cooldown window has elapsed."""
        if not self.active:
            return False
        with self._lock:
            if self._last_sent_at > 0.0 and (now - self._last_sent_at) < self.cooldown_s:
                return False
            self._last_sent_at = now
            self.sent_count += 1
            return True

    def notify(self, event: MotionEvent, *, now: float | None = None) -> bool:
        """Trigger non-blocking notification(s) if `event` is MOTION_START and not debounced."""
        if event.kind != "MOTION_START":
            return False
        ts = time.time() if now is None else now
        if not self.should_dispatch(ts):
            return False

        payload = {
            "source": "sniff-sniff",
            "event": event.to_dict(),
        }
        thread = threading.Thread(
            target=self._deliver,
            args=(event.message, payload),
            name="motion-notifier",
            daemon=True,
        )
        thread.start()
        return True

    def _deliver(self, message: str, payload: dict[str, Any]) -> None:
        if self.desktop_enabled:
            notify_bin = shutil.which("notify-send")
            if notify_bin:
                try:
                    subprocess.run(
                        [notify_bin, "-a", "Sniff Sniff", "RF Motion Detected", message],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=3.0,
                        check=False,
                    )
                except Exception:
                    pass

        if self.webhook_url:
            try:
                data = json.dumps(payload).encode("utf-8")
                req = urllib.request.Request(
                    self.webhook_url,
                    data=data,
                    headers={"Content-Type": "application/json", "User-Agent": "sniff-sniff"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=3.0):
                    pass
            except Exception:
                pass
