"""Finding, describing, unmounting, opening and ejecting disks with diskutil and authopen."""
from __future__ import annotations

import array
import os
import plistlib
import re
import socket
import subprocess
import time

from .bootconfig import device_by_dtb, read_boot_dtb
from .config import AUTHOPEN, BIG_DISK, DISKUTIL, LINUX_CONTENT, MAC_CONTENT
from .progress import Cancelled, Progress
from .sigil import describe, read_card_id


def _plist(cmd):
    return plistlib.loads(subprocess.run(cmd, capture_output=True, check=True).stdout)


def boot_whole_disk():
    try:
        return _plist([DISKUTIL, "info", "-plist", "/"]).get("ParentWholeDisk")
    except Exception:
        return None


def describe_disk(entry: dict, boot) -> dict:
    did = entry.get("DeviceIdentifier", "")
    try:
        info = _plist([DISKUTIL, "info", "-plist", did])
    except Exception:
        info = {}
    parts = [{"id": p.get("DeviceIdentifier", ""), "size": int(p.get("Size", 0) or 0),
              "name": p.get("VolumeName", "") or "", "content": p.get("Content", "") or ""}
             for p in entry.get("Partitions", [])]
    size = int(info.get("TotalSize") or info.get("Size") or entry.get("Size") or 0)
    problems, warnings = [], []
    if not re.fullmatch(r"disk\d+", did):
        problems.append("Not a whole disk")
    if info.get("Internal"):
        problems.append("Internal disk")
    if boot and did == boot:
        problems.append("This is your Mac's startup disk")
    if entry.get("Content") in MAC_CONTENT or any(p["content"] in MAC_CONTENT for p in parts):
        problems.append("Has Mac (APFS/HFS) partitions, so it looks like a Mac drive, not an SD card")
    if size <= 0:
        problems.append("Couldn't read its size")
    if size > BIG_DISK:
        warnings.append("Bigger than 512 GB. Most SD cards aren't, so double-check")
    fat = next((p["id"] for p in parts if p["name"].upper() == "ROCKNIX"), None)
    linux = next((p["id"] for p in parts if p["content"] in LINUX_CONTENT), None)
    boot_mount = part_mountpoint(fat) if fat else None
    boot_dtb = read_boot_dtb(boot_mount) if boot_mount else None
    dev = device_by_dtb(boot_dtb)
    card_id = read_card_id(boot_mount) if boot_mount else None
    return {"id": did, "size": size, "media": info.get("MediaName", "") or "",
            "bus": info.get("BusProtocol", "") or "", "parts": parts,
            "problems": problems, "warnings": warnings,
            "rocknix": bool(fat and linux), "fat_part": fat, "linux_part": linux,
            "boot_mounted": bool(boot_mount), "boot_dtb": boot_dtb,
            "boot_device": dev["name"] if dev else boot_dtb,
            "card_id": card_id, "sigil": describe(card_id) if card_id else None}


def part_mountpoint(part: str):
    try:
        return _plist([DISKUTIL, "info", "-plist", part]).get("MountPoint") or None
    except Exception:
        return None


def list_disks() -> list:
    data = _plist([DISKUTIL, "list", "-plist", "external", "physical"])
    boot = boot_whole_disk()
    return [describe_disk(e, boot) for e in data.get("AllDisksAndPartitions", [])]


def find_disk(did: str) -> dict:
    for d in list_disks():
        if d["id"] == did:
            return d
    raise RuntimeError("/dev/%s isn't connected any more. Refresh and pick the card again." % did)


def unmount(disk: str, prog: Progress):
    r = None
    for extra in ([], ["force"]):
        r = subprocess.run([DISKUTIL, "unmountDisk"] + extra + ["/dev/" + disk], capture_output=True, text=True)
        if r.returncode == 0:
            prog.log(r.stdout.strip() or "Unmounted /dev/" + disk)
            return
    raise RuntimeError("Couldn't unmount /dev/%s: %s" % (disk, (r.stderr or r.stdout).strip()))


def authopen(path: str) -> int:
    """Open a disk device read/write through macOS's /usr/libexec/authopen. It shows the system
    password dialog and passes the open file back over a socket, so nothing else runs as admin."""
    if not re.fullmatch(r"/dev/r?disk\d+(s\d+)?", path):
        raise RuntimeError("Unexpected device path: %s" % path)
    ours, theirs = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        p = subprocess.Popen([AUTHOPEN, "-stdoutpipe", "-o", str(os.O_RDWR), path],
                             stdout=theirs, stderr=subprocess.PIPE)
        theirs.close()
        fds = array.array("i")
        try:
            _, anc, _, _ = ours.recvmsg(256, socket.CMSG_SPACE(fds.itemsize))
            for level, kind, data in anc:
                if level == socket.SOL_SOCKET and kind == socket.SCM_RIGHTS:
                    fds.frombytes(data[:len(data) - len(data) % fds.itemsize])
        finally:
            err = p.communicate()[1].decode(errors="replace").strip()
        if fds:
            return fds[0]
        if p.returncode != 0 and ("cancel" in err.lower() or "-128" in err or not err):
            raise Cancelled()
        raise RuntimeError("macOS wouldn't open %s: %s" % (path, err or "exit code %d" % p.returncode))
    finally:
        ours.close()


def eject(disk: str, prog: Progress, tries: int = 6):
    """Eject the card. Right after the ROCKNIX drive mounts, Spotlight often holds it for a few
    seconds, so retry; everything has been written and synced by now, so finally force it."""
    r = None
    for i in range(tries):
        r = subprocess.run([DISKUTIL, "eject", "/dev/" + disk], capture_output=True, text=True)
        if r.returncode == 0:
            prog.log((r.stdout or "").strip() or "Ejected /dev/" + disk)
            return True
        if i == 0:
            prog.set(force=True, message="Waiting for macOS to let go of the card (Spotlight)")
        time.sleep(2)
    subprocess.run([DISKUTIL, "unmountDisk", "force", "/dev/" + disk], capture_output=True, text=True)
    r = subprocess.run([DISKUTIL, "eject", "/dev/" + disk], capture_output=True, text=True)
    if r.returncode == 0:
        prog.log("Ejected /dev/%s (forced: Spotlight was holding it; everything was already saved)" % disk)
        return True
    prog.log("Couldn't eject the card automatically. Eject ROCKNIX in Finder before removing it.")
    return False
