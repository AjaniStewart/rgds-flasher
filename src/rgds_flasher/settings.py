"""Your saved choices: games folder, device and latest backup (a small JSON file)."""
from __future__ import annotations

import json
import os
import time

from .config import CONFIG_PATH, DEFAULT_DEVICE, DEFAULT_GAMES_DIR, DEVICES


class Settings:
    def __init__(self, lock, path: str = CONFIG_PATH):
        self.lock, self.path = lock, path
        self.data = self._load()
        if not self.data.get("default_games_v1"):  # one-time switch to the default games folder
            self.data["default_games_v1"] = True
            if os.path.isdir(DEFAULT_GAMES_DIR):
                self.data["games_dir"] = DEFAULT_GAMES_DIR
            try:
                self.save()
            except OSError:
                pass

    def _load(self) -> dict:
        try:
            with open(self.path) as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w") as f:
            json.dump(self.data, f, indent=2)

    # ---- games folder
    def games_dir(self):
        """Your chosen games folder, else ~/Downloads/roms if it exists."""
        gd = self.data.get("games_dir")
        if gd:
            return gd
        return DEFAULT_GAMES_DIR if os.path.isdir(DEFAULT_GAMES_DIR) else None

    def set_games_dir(self, path):
        path = os.path.abspath(os.path.expanduser((path or "").strip()))
        if not os.path.isdir(path):
            raise ValueError("No folder at %s" % path)
        with self.lock:
            self.data["games_dir"] = path
            self.save()

    # ---- device
    def device(self) -> dict:
        return next((d for d in DEVICES if d["id"] == self.data.get("device")), None) or \
            next(d for d in DEVICES if d["id"] == DEFAULT_DEVICE)

    def set_device(self, dev_id):
        if not any(d["id"] == dev_id for d in DEVICES):
            raise ValueError("Unknown device")
        with self.lock:
            self.data["device"] = dev_id
            self.save()

    # ---- backups
    def last_backup(self):
        lb = self.data.get("last_backup")
        return lb if lb and os.path.isdir(lb.get("path", "")) else None

    def record_backup(self, info: dict) -> bool:
        """Remember a backup. Returns True if it also became the games folder (none was set)."""
        with self.lock:
            self.data["last_backup"] = {"path": info["path"], "files": info["files"], "bytes": info["bytes"],
                                        "when": time.strftime("%Y-%m-%d %H:%M")}
            set_games = not self.data.get("games_dir")
            if set_games:
                self.data["games_dir"] = os.path.join(info["path"], "roms")
            self.save()
        return set_games
