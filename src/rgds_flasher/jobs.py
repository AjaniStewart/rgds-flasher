"""Running one background job at a time and exposing its progress to the web UI."""
from __future__ import annotations

import os
import threading

from .disks import authopen, eject, find_disk, unmount
from .progress import Busy, Cancelled, Progress, fmt


class JobRunner:
    """Owns the current job. Subclasses call run_simple() or run_card_task()."""

    def __init__(self):
        self.lock = threading.Lock()
        self.job = None

    def _start(self, kind, message, card=None):
        with self.lock:
            if self.job and self.job["running"]:
                raise Busy("Something is already running")
            # sigil: the card's sigil (the UI shows it on the closed lid); map: the flash's write map
            self.job = {"kind": kind, "running": True, "phase": "starting", "fraction": 0.0,
                        "message": message, "log": [], "done": False, "ok": None,
                        "sigil": card.get("sigil") if card else None, "map": None}
            return self.job

    def _finish(self, job, ok, message=None):
        with self.lock:
            job.update(running=False, done=True, ok=ok)
            if message:
                job["message"] = message
            job["phase"] = "done" if ok else "error"

    def _progress_for(self, job) -> Progress:
        def update(st):
            with self.lock:
                job.update(phase=st["phase"], fraction=st["fraction"], message=st["message"], log=st["log"])
                job.update({k: st[k] for k in ("sigil", "map") if k in st})
        return Progress(update)

    def job_view(self):
        with self.lock:
            return dict(self.job, log=list(self.job["log"])) if self.job else None

    def busy(self) -> bool:
        job = self.job
        return bool(job and job["running"])

    def run_simple(self, kind, fn, message, card=None):
        """Run fn(prog) in the background. fn returns the message shown when it's done."""
        job = self._start(kind, message, card)

        def run():
            prog = self._progress_for(job)
            try:
                self._finish(job, True, fn(prog))
            except Exception as e:  # report everything in the app
                prog.log("ERROR: %s" % e)
                self._finish(job, False, str(e))
        threading.Thread(target=run, daemon=True).start()

    def run_card_task(self, kind, d, work, message):
        """Unmount the card, run work(card, prog, open_dev), then eject it.

        open_dev(path) opens a disk device through authopen (the macOS password dialog) and
        returns a file descriptor; open_dev.close(fd) closes it."""
        job = self._start(kind, message, d)

        def run():
            prog = self._progress_for(job)
            fds = []

            def open_dev(path):
                prog.set(force=True, message="Enter your Mac password in the macOS dialog to open the card")
                fd = authopen(path)
                fds.append(fd)
                prog.log("Opened %s" % path)
                return fd

            def close_dev(fd):
                if fd in fds:
                    fds.remove(fd)
                    os.close(fd)
            open_dev.close = close_dev

            def close_all():
                while fds:
                    try:
                        os.close(fds.pop())
                    except OSError:
                        pass
            try:
                prog.log("Target: /dev/%s, %s %s%s" % (d["id"], fmt(d["size"]), d["media"],
                                                      " (%s)" % d["sigil"]["name"] if d.get("sigil") else ""))
                unmount(d["id"], prog)
                card = find_disk(d["id"])
                if card["problems"] or card["size"] != d["size"]:
                    raise RuntimeError("/dev/%s changed since you picked it. Refresh and try again." % d["id"])
                done_msg = work(card, prog, open_dev)
                close_all()
                eject(d["id"], prog)
                self._finish(job, True, done_msg)
            except Cancelled:
                prog.log("Cancelled at the password prompt")
                self._finish(job, False, "Cancelled (password not entered). The card is unmounted but unchanged.")
            except Exception as e:  # report everything in the app
                prog.log("ERROR: %s" % e)
                self._finish(job, False, str(e))
            finally:
                close_all()

        threading.Thread(target=run, daemon=True).start()
