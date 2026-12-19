"""Listing the games on the card and backing them up to the Mac."""
from __future__ import annotations

import os
import shutil
import subprocess
import time

from .ext4 import card_tree, debugfs_for, dq, dump_errors, find_roms_root, summarize_card
from .progress import Progress, fmt


def scan_card(d: dict, e2fsck: str, prog: Progress, open_dev):
    """List the games ROCKNIX sees on the card. Returns a summary dict, or None if there are none yet."""
    debugfs = debugfs_for(e2fsck)
    fd = open_dev("/dev/" + d["linux_part"])
    dev, fds = open_dev.path(fd), (fd,)
    prog.set(force=True, phase="scan", message="Finding the games on the card")
    root, _ = find_roms_root(debugfs, dev, fds, prog)
    files = card_tree(debugfs, dev, fds, root) if root else None
    open_dev.close(fd)
    if files is None:
        return None
    summary = summarize_card(files, root)
    for s in summary["systems"]:
        prog.log("%s: %d file(s), %s" % (s["name"], s["files"], fmt(s["bytes"])))
    return summary


def backup_card(d: dict, e2fsck: str, dest_root: str, prog: Progress, open_dev):
    """Copy the card's roms folder (games and any saves next to them) and ROCKNIX's .config
    folder to a new dated folder on this Mac, then check every file arrived at the right size.
    Returns {"path", "files", "bytes", "summary"}, or None when the card has no roms folder."""
    debugfs = debugfs_for(e2fsck)
    if not d["linux_part"]:
        raise RuntimeError("This card has no STORAGE partition, so there's nothing to back up.")
    fd = open_dev("/dev/" + d["linux_part"])
    dev, fds = open_dev.path(fd), (fd,)
    prog.set(force=True, phase="scan", fraction=0.0, message="Finding the games on the card")
    root, _ = find_roms_root(debugfs, dev, fds, prog)
    files = card_tree(debugfs, dev, fds, root) if root else None
    if files is None:
        prog.log("No games folder on the card, so there's nothing to back up")
        open_dev.close(fd)
        return None
    summary = summarize_card(files, root)
    prog.log("Found on the card: %d file(s), %s" % (summary["files"], fmt(summary["bytes"])))
    for s in summary["systems"]:
        prog.log("  %s: %d file(s), %s" % (s["name"], s["files"], fmt(s["bytes"])))

    os.makedirs(dest_root, exist_ok=True)
    free = shutil.disk_usage(dest_root).free
    need = summary["bytes"] + 200 * 10**6
    if need > free:
        raise RuntimeError("Not enough space on this Mac for the backup: it needs %s, you have %s free."
                           % (fmt(need), fmt(free)))
    stamp, n = time.strftime("%Y-%m-%d %H.%M.%S"), 1
    dest = os.path.join(dest_root, stamp)
    while os.path.exists(dest):  # two backups within the same second
        n += 1
        dest = os.path.join(dest_root, "%s (%d)" % (stamp, n))
    os.makedirs(os.path.join(dest, "roms"))
    total, done = max(summary["bytes"], 1), 0
    for s in summary["systems"]:
        prog.set(force=True, phase="backup", fraction=done / total,
                 message="Backing up %s (%s of %s)" % (s["name"], fmt(done), fmt(summary["bytes"])))
        r = subprocess.run([debugfs, "-R", "rdump %s %s" % (dq(root + "/" + s["name"]), dq(os.path.join(dest, "roms"))),
                            dev], capture_output=True, text=True, errors="surrogateescape", pass_fds=fds)
        for line in dump_errors(r.stderr)[:5]:
            prog.log("[%s] %s" % (s["name"], line))
        done += s["bytes"]
    for path, _ in files:  # loose files sitting directly in the games folder
        rel = path[len(root) + 1:]
        if "/" not in rel:
            subprocess.run([debugfs, "-R", "dump %s %s" % (dq(path), dq(os.path.join(dest, "roms", rel))), dev],
                           capture_output=True, text=True, errors="surrogateescape", pass_fds=fds)
    prog.set(force=True, phase="backup", fraction=1.0, message="Backing up ROCKNIX settings")
    subprocess.run([debugfs, "-R", "rdump %s %s" % (dq("/.config"), dq(dest)), dev],
                   capture_output=True, text=True, errors="surrogateescape", pass_fds=fds)
    open_dev.close(fd)

    def local(p):
        return os.path.join(dest, "roms", p[len(root) + 1:])
    missing = [p for p, sz in files if not os.path.isfile(local(p)) or os.path.getsize(local(p)) != sz]
    if missing:
        raise RuntimeError("The backup is incomplete: %d file(s) didn't copy correctly (first: %s). "
                           "Nothing was erased." % (len(missing), missing[0]))
    with open(os.path.join(dest, "README.txt"), "w") as f:
        f.write("RG DS card backup made %s by RG DS Flasher.\n\n"
                "roms/     the card's games, plus any saves stored next to them\n"
                ".config/  ROCKNIX's settings folder (some emulators keep saves here)\n\n"
                "To put the games back after reflashing: boot the card in the RG DS once, then in\n"
                "RG DS Flasher choose this backup's roms folder as your games folder and press X.\n"
                % time.strftime("%Y-%m-%d %H:%M"))
    prog.log("Backup checked: all %d file(s) copied to %s" % (len(files), dest))
    return {"path": dest, "files": len(files), "bytes": summary["bytes"], "summary": summary}
