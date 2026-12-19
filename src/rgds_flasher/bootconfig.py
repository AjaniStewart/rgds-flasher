"""The card's boot config: which device tree (dtb) extlinux.conf tells U-Boot to load.

Pure file edits on a mounted ROCKNIX (FAT) partition; see boot_setup.py for mounting it."""
from __future__ import annotations

import os
import re

from .config import DEVICES


def read_boot_dtb(mount: str):
    """The device tree a ROCKNIX boot partition is set to boot, '(auto)' for FDTDIR, or None."""
    try:
        with open(os.path.join(mount, "extlinux", "extlinux.conf")) as f:
            text = f.read()
    except OSError:
        return None
    m = re.search(r"^[ \t]*FDT[ \t]+(\S+)", text, re.M)
    if m:
        return os.path.basename(m.group(1))
    return "(auto)" if re.search(r"^[ \t]*FDTDIR[ \t]", text, re.M) else None


def write_boot_dtb(mount: str, dtb: str):
    """Point extlinux.conf's FDT line at device_trees/<dtb>. Edits the file in place (no rename),
    reads it back, and returns the previous value."""
    if not os.path.isfile(os.path.join(mount, "device_trees", dtb)):
        raise RuntimeError("This ROCKNIX image has no %s, so it doesn't support that device." % dtb)
    conf = os.path.join(mount, "extlinux", "extlinux.conf")
    with open(conf) as f:
        text = f.read()
    old = read_boot_dtb(mount)
    line = "FDT /device_trees/%s" % dtb
    if re.search(r"^[ \t]*FDT(DIR)?[ \t]+\S+", text, re.M):
        new = re.sub(r"^([ \t]*)FDT(DIR)?[ \t]+\S+", lambda m: m.group(1) + line, text, count=1, flags=re.M)
    else:
        new = re.sub(r"^([ \t]*)LINUX[ \t]+\S+.*$", lambda m: m.group(0) + "\n" + m.group(1) + line,
                     text, count=1, flags=re.M)
        if new == text:
            raise RuntimeError("extlinux.conf doesn't look like a ROCKNIX boot config.")
    if new != text:
        with open(conf, "r+") as f:
            f.seek(0)
            f.write(new)
            f.truncate()
            f.flush()
            os.fsync(f.fileno())
    if read_boot_dtb(mount) != dtb:
        raise RuntimeError("Wrote extlinux.conf but it didn't stick. Try again.")
    return old


def device_by_dtb(dtb):
    return next((dv for dv in DEVICES if dv["dtb"] == dtb), None)
