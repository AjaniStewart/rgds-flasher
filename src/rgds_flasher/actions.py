"""The card actions behind the A/B/X/Y buttons: flash, repair, copy games, back up, list, fix boot."""
from __future__ import annotations

import os
import re
import shutil

from .boot_setup import set_boot_device
from .config import BACKUP_ROOT, find_e2fsck
from .disks import eject, find_disk, part_mountpoint
from .helper import stage_games
from .image import write_image
from .privileged import run_root
from .progress import Cancelled, fmt
from .sigil import new_id, write_card_id


class CardActions:
    """Mixed into App. Expects self.settings, self.card_contents, self.image and the JobRunner API."""

    # ---- checks shared by the actions
    def checked_disk(self, body) -> dict:
        did, size = str(body.get("disk", "")), int(body.get("size", 0))
        if not re.fullmatch(r"disk\d+", did):
            raise ValueError("Bad disk name")
        d = find_disk(did)
        if d["problems"]:
            raise ValueError("Can't use /dev/%s: %s" % (did, "; ".join(d["problems"])))
        if d["size"] != size:
            raise ValueError("/dev/%s changed since you picked it. Refresh and pick again." % did)
        return d

    def rocknix_card(self, body, what="Reading the card"):
        d = self.checked_disk(body)
        e2 = find_e2fsck()
        if not e2:
            raise ValueError("%s needs e2fsprogs. In Terminal: brew install e2fsprogs" % what)
        if not d["rocknix"]:
            raise ValueError("That card doesn't have ROCKNIX on it yet. Flash it first.")
        return d, e2

    @staticmethod
    def _params(card, e2, **extra):
        return dict({"disk": card["id"], "size": card["size"], "e2fsck": e2}, **extra)

    # ---- A: flash
    def start_flash(self, body):
        d = self.checked_disk(body)
        if body.get("confirm") != d["id"]:
            raise ValueError("Type %s to confirm" % d["id"])
        img = self.image
        if not img or not os.path.isfile(img["path"]):
            raise ValueError("No image ready. Download one first.")
        image, verify = img["path"], bool(body.get("verify", True))
        backup = bool(body.get("backup")) and d["rocknix"]
        device = self.settings.device()
        card_id = d.get("card_id") or new_id()  # a reflashed card keeps its sigil
        e2 = find_e2fsck()
        if backup and not e2:
            raise ValueError("Backing up needs e2fsprogs (brew install e2fsprogs), or untick the backup.")

        def work(card, prog, open_dev):
            info = None
            if backup:
                try:
                    info = self._backup(card, e2, prog)
                except Cancelled:
                    raise
                except Exception as e:
                    why = "%s: %s" % (e.strerror, e.filename) if isinstance(e, OSError) and e.strerror else str(e)
                    raise RuntimeError("The backup failed, so the card was NOT erased. %s" % why) from e
            fd = open_dev("/dev/r" + card["id"])
            write_image(image, fd, prog, verify=verify, card_size=card["size"])
            open_dev.close(fd)
            try:
                set_boot_device(card["id"], device, prog, card_id=card_id)
            except RuntimeError as e:
                raise RuntimeError("The card was written and verified, but one step is left: %s" % e) from e
            if info:
                prog.log("To put your games back: boot the card in the RG DS once, then press X here "
                         "(your games folder is %s)." % self.settings.games_dir())
                return ("Done, set up for the %s. Backup saved first (%d files): boot the card once, then press X "
                        "to copy your games back." % (device["name"], info["files"]))
            return "Done, set up for the %s. Put the card in and let the first boot finish." % device["name"]
        self.run_card_task("flash", d, work, "Unmounting the card")

    # ---- B: repair
    def start_repair(self, body):
        d, e2 = self.rocknix_card(body, "Repair")

        def work(card, prog, open_dev):
            run_root("repair", self._params(card, e2), prog)
            return "Repair finished. Put the card back in and boot with the charger connected."
        self.run_card_task("repair", d, work, "Unmounting the card")

    # ---- X: copy games
    def start_games(self, body):
        d, e2 = self.rocknix_card(body, "Copying games")
        gd = self.settings.games_dir()
        if not gd or not os.path.isdir(gd):
            raise ValueError("Choose your games folder first")

        def work(card, prog, open_dev):
            prog.set(force=True, phase="scan", message="Preparing your games")
            stage = stage_games(gd)
            try:
                n = run_root("games", self._params(card, e2, games_dir=stage), prog)
            finally:
                shutil.rmtree(stage, ignore_errors=True)
            return ("Copied %d new game file(s). Put the card back in your RG DS." % n) if n else \
                "Nothing new to copy: everything in your folder is already on the card."
        self.run_card_task("games", d, work, "Unmounting the card")

    # ---- Y: back up
    def _backup(self, card, e2, prog):
        os.makedirs(BACKUP_ROOT, exist_ok=True)
        info = run_root("backup", self._params(card, e2, dest_root=BACKUP_ROOT, uid=os.getuid(), gid=os.getgid()),
                        prog)
        if info:
            with self.lock:
                self.card_contents[card["id"]] = info["summary"]
            if self.settings.record_backup(info):
                prog.log("Set your games folder to the backup, so X copies it back")
        return info

    def start_backup(self, body):
        d, e2 = self.rocknix_card(body, "Backing up")

        def work(card, prog, open_dev):
            info = self._backup(card, e2, prog)
            if not info:
                return "There's no games folder on this card yet, so there was nothing to back up."
            return "Backed up %d file(s), %s, to %s" % (info["files"], fmt(info["bytes"]), info["path"])
        self.run_card_task("backup", d, work, "Unmounting the card")

    # ---- list what's on the card
    def start_scan(self, body):
        d, e2 = self.rocknix_card(body)

        def work(card, prog, open_dev):
            summary = run_root("scan", self._params(card, e2), prog)
            if not summary:
                return "There's no games folder on this card yet. Boot it in the RG DS once."
            with self.lock:
                self.card_contents[card["id"]] = summary
            return "Found %d file(s), %s, in %d system folder(s)" % (summary["files"], fmt(summary["bytes"]),
                                                                     len(summary["systems"]))
        self.run_card_task("scan", d, work, "Unmounting the card")

    # ---- fix the boot config (no password)
    def start_fixboot(self, body):
        d = self.checked_disk(body)
        if not d["fat_part"]:
            raise ValueError("That card has no ROCKNIX boot partition. Flash it first.")
        dev = self.settings.device()

        def fn(prog):
            prog.log("Target: /dev/%s, %s %s" % (d["id"], fmt(d["size"]), d["media"]))
            set_boot_device(d["id"], dev, prog, wait=15, card_id=d.get("card_id") or new_id())
            eject(d["id"], prog)
            return "Boot config set for the %s. Put the card in and power on." % dev["name"]
        self.run_simple("fixboot", fn, "Setting the boot config", card=d)

    # ---- give an existing card a sigil (no password)
    def assign_sigil(self, body):
        d = self.checked_disk(body)
        if d.get("card_id"):
            return
        mount = part_mountpoint(d["fat_part"]) if d["fat_part"] else None
        if not mount:
            raise ValueError("The card's ROCKNIX drive isn't mounted. Unplug the card and plug it back in.")
        try:
            write_card_id(mount, new_id())
        except PermissionError:
            raise ValueError("macOS didn't allow access to the card's ROCKNIX drive. Allow it when asked "
                             "(or under Privacy & Security > Files & Folders > Removable Volumes).") from None
