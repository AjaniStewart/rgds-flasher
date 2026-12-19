"""Checking and fixing both card partitions (fsck_msdos and e2fsck)."""
from __future__ import annotations

import os

from .config import E2FSCK_PATHS, FSCK_MSDOS
from .ext4 import run_logged
from .progress import Progress


def repair(d: dict, e2fsck: str, prog: Progress, open_dev):
    if not (d["fat_part"] and d["linux_part"]):
        raise RuntimeError("This card doesn't have the ROCKNIX and STORAGE partitions, so there's nothing "
                           "to repair. Flash it instead.")
    if e2fsck not in E2FSCK_PATHS or not os.access(e2fsck, os.X_OK):
        raise RuntimeError("e2fsck not found. Install it with: brew install e2fsprogs")
    prog.set(force=True, phase="repair", fraction=0.15, message="Checking the ROCKNIX (FAT) partition")
    fat_fd, ext_fd = open_dev("/dev/" + d["fat_part"]), open_dev("/dev/" + d["linux_part"])
    fat_code = run_logged([FSCK_MSDOS, "-y", open_dev.path(fat_fd)], "fat", prog, (fat_fd,))
    prog.set(force=True, phase="repair", fraction=0.45,
             message="Checking the STORAGE (ext4) partition. This can take a minute")
    code = run_logged([e2fsck, "-f", "-y", open_dev.path(ext_fd)], "ext4", prog, (ext_fd,))
    if code & ~3:  # 0 = clean, 1/2 = errors fixed; 4+ = left uncorrected or failed
        raise RuntimeError("e2fsck couldn't fix everything (exit code %d). Reflashing is the next step." % code)
    if fat_code != 0:
        prog.log("Note: fsck_msdos exited with code %d. If the card still won't boot, reflash it." % fat_code)
    prog.log("STORAGE: %s" % ("no problems found" if code == 0 else "problems found and fixed"))
