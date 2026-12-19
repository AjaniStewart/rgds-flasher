"""Progress reporting, size formatting and the app's own exceptions."""
from __future__ import annotations

import time


class Cancelled(Exception):
    """The password prompt was cancelled; nothing was changed."""


class Busy(Exception):
    """Another job is already running."""


def fmt(n) -> str:
    """Human-readable size in decimal units, like Finder ("62.5 GB")."""
    n = float(n or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1000 or unit == "TB":
            return ("%d %s" % (n, unit)) if unit == "B" else ("%.1f %s" % (n, unit))
        n /= 1000.0
    return "%.1f TB" % n


class Progress:
    """Collects a task's phase, progress and log, and hands each update to on_update."""

    def __init__(self, on_update=None):
        self.on_update = on_update
        self.state = {"phase": "starting", "fraction": 0.0, "message": "", "log": [],
                      "done": False, "ok": None}
        self._last = 0.0

    def set(self, force=False, **kw):
        self.state.update(kw)
        now = time.time()
        if force or now - self._last > 0.25:
            self._last = now
            self._flush()

    def log(self, line):
        self.state["log"] = (self.state["log"] + [line])[-400:]
        self.set(force=True)

    def _flush(self):
        if self.on_update:
            self.on_update(dict(self.state, log=list(self.state["log"])))
