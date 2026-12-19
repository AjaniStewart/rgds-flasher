"""Mount the card's ROCKNIX partition (no password needed) and set its device tree."""
from __future__ import annotations

import subprocess
import time

from .bootconfig import device_by_dtb, write_boot_dtb
from .config import DISKUTIL
from .disks import find_disk, part_mountpoint
from .progress import Progress
from .sigil import describe, write_card_id


def set_boot_device(disk: str, device: dict, prog: Progress, wait: float = 40, card_id=None):
    """Mount the card's ROCKNIX partition (no password needed) and point it at device's dtb.
    Right after a flash macOS takes a few seconds to notice the new partitions, hence the retries.
    With card_id, also stores the card's sigil there (see sigil.py) and reports it as prog's sigil."""
    prog.set(force=True, phase="config", message="Setting the card up for the %s" % device["name"])
    deadline, last = time.time() + wait, "the ROCKNIX partition didn't appear"
    while True:
        try:
            d = find_disk(disk)
            fat = d["fat_part"] or next((p["id"] for p in d["parts"] if p["id"] == disk + "s1"), None)
            if fat:
                mount = part_mountpoint(fat)
                if not mount:
                    r = subprocess.run([DISKUTIL, "mount", "/dev/" + fat], capture_output=True, text=True)
                    mount = part_mountpoint(fat)
                    if not mount:
                        last = (r.stderr or r.stdout).strip() or "couldn't mount it"
                if mount:
                    old = write_boot_dtb(mount, device["dtb"])
                    if old == device["dtb"]:
                        prog.log("Boot config already set for the %s" % device["name"])
                    else:
                        was = device_by_dtb(old)
                        prog.log("Boot config: %s -> %s (%s)" % (was["name"] if was else (old or "none"),
                                                                device["name"], device["dtb"]))
                    if card_id:
                        sigil = describe(write_card_id(mount, card_id))
                        prog.set(force=True, sigil=sigil)
                        prog.log("Card sigil: %s" % sigil["name"])
                    return
        except PermissionError:
            raise RuntimeError("macOS didn't allow access to the card's ROCKNIX drive. Allow it when asked "
                               "(or under Privacy & Security > Files & Folders > Removable Volumes), "
                               "then try again.") from None
        except RuntimeError as e:
            if "doesn't support" in str(e) or "didn't stick" in str(e) or "boot config" in str(e):
                raise
            last = str(e)
        if time.time() > deadline:
            raise RuntimeError("Couldn't open the card's ROCKNIX partition to set the device (%s). Unplug the card, "
                               "plug it back in, then press Fix boot config." % last)
        time.sleep(2)
