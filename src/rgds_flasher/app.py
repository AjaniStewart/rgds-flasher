"""The app's state: chosen image and release, games folder, device, and the current job."""
from __future__ import annotations

import os
import subprocess
import sys
import threading

from .actions import CardActions
from .config import BACKUP_ROOT, CACHE_DIR, DEFAULT_GAMES_DIR, DEVICES, find_e2fsck
from .jobs import JobRunner
from .library import summarize_games
from .progress import fmt
from .releases import cached_image, download_image, fetch_releases
from .settings import Settings


class App(JobRunner, CardActions):
    def __init__(self, cache_dir: str = CACHE_DIR):
        JobRunner.__init__(self)
        self.cache_dir = cache_dir
        self.settings = Settings(self.lock)
        self.release = None
        self.releases = []
        self.release_error = None
        self.image = None
        self.card_contents = {}

    # ---- releases and the image to flash
    def refresh_release(self):
        try:
            rels = fetch_releases()
            with self.lock:
                cur = self.release["tag"] if self.release else None
                rel = next((r for r in rels if r["tag"] == cur), rels[0])
                self.releases, self.release, self.release_error = rels, rel, None
                if not self.image or self.image.get("source") == "download":
                    self.image = cached_image(rel, self.cache_dir)
        except Exception as e:
            with self.lock:
                self.release_error = "Couldn't reach GitHub: %s" % e

    def select_release(self, tag):
        with self.lock:
            rel = next((r for r in self.releases if r["tag"] == tag), None)
            if not rel:
                raise ValueError("Unknown release %s" % tag)
            self.release = rel
            if not self.image or self.image.get("source") == "download":
                self.image = cached_image(rel, self.cache_dir)

    def use_local(self, path):
        path = os.path.abspath(os.path.expanduser((path or "").strip()))
        if not os.path.isfile(path):
            raise ValueError("No file at %s" % path)
        if not (path.endswith(".img") or path.endswith(".img.gz")):
            raise ValueError("Pick a .img or .img.gz file")
        with self.lock:
            self.image = {"path": path, "name": os.path.basename(path), "size": os.path.getsize(path),
                          "source": "local", "label": "Local file: %s" % os.path.basename(path)}

    def start_download(self):
        rel = self.release
        if not rel:
            raise ValueError(self.release_error or "Release info not loaded yet")

        def fn(prog):
            prog.set(force=True, phase="download")

            def on_progress(got, total):
                prog.set(phase="download", fraction=got / max(total, 1),
                         message="Downloading %s of %s" % (fmt(got), fmt(total)))
            digest = download_image(rel, self.cache_dir, on_progress)
            with self.lock:
                self.image = cached_image(rel, self.cache_dir)
            prog.log("Saved %s" % os.path.join(self.cache_dir, rel["name"]))
            prog.log("sha256 %s%s" % (digest, " (matches GitHub)" if rel["sha256"] else ""))
            return "Image ready: ROCKNIX %s" % rel["tag"]
        self.run_simple("download", fn, "Starting download")

    # ---- games folder on the Mac
    def games(self):
        gd = self.settings.games_dir()
        if not gd:
            return {"dir": None}
        if not os.path.isdir(gd):
            return {"dir": gd, "error": "That folder isn't there any more. Choose it again."}
        try:
            return summarize_games(gd)
        except OSError as e:
            return {"dir": gd, "error": "Couldn't read the folder: %s" % e}

    def pick_games_dir(self):
        r = subprocess.run(["osascript", "-e", 'POSIX path of (choose folder with prompt '
                            '"Choose the folder where you keep your games")'], capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip():
            self.settings.set_games_dir(r.stdout.strip())
        elif "-128" not in r.stderr:
            raise ValueError("Couldn't open the folder picker. Paste the folder's path instead.")

    def reset_games_dir(self):
        os.makedirs(DEFAULT_GAMES_DIR, exist_ok=True)
        self.settings.set_games_dir(DEFAULT_GAMES_DIR)

    def use_backup_as_games(self):
        lb = self.settings.last_backup()
        if not lb or not os.path.isdir(os.path.join(lb["path"], "roms")):
            raise ValueError("No backup found")
        self.settings.set_games_dir(os.path.join(lb["path"], "roms"))

    @staticmethod
    def _open_in_finder(path):
        r = subprocess.run(["/usr/bin/open", path], capture_output=True, text=True)
        if r.returncode != 0:
            raise ValueError("Couldn't open Finder: %s" % (r.stderr.strip() or "unknown error"))

    def reveal_games_dir(self):
        gd = self.settings.games_dir()
        if not gd or not os.path.isdir(gd):
            raise ValueError("Choose a games folder first")
        self._open_in_finder(gd)

    def reveal_backup(self):
        lb = self.settings.last_backup()
        path = lb["path"] if lb else BACKUP_ROOT
        if not os.path.isdir(path):
            raise ValueError("No backups yet")
        self._open_in_finder(path)

    # ---- everything the web UI shows
    def state(self):
        with self.lock:
            rel, err, img = self.release, self.release_error, self.image
        return {"release": rel, "release_error": err, "image": img, "e2fsck": find_e2fsck(),
                "releases": self.releases, "devices": DEVICES, "device": self.settings.device(),
                "last_backup": self.settings.last_backup(), "card_contents": self.card_contents,
                "games_dir": self.settings.games_dir(), "default_games_dir": DEFAULT_GAMES_DIR,
                "platform": sys.platform, "job": self.job_view()}

    def start_background_refresh(self):
        threading.Thread(target=self.refresh_release, daemon=True).start()
