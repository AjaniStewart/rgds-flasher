"""The root helper: runs card jobs that need root, started with sudo in a terminal window."""
from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import subprocess
import sys

from .backup import backup_card, scan_card
from .config import E2FSCK_PATHS, WORK_DIR
from .disks import find_disk
from .ext4 import run_logged
from .progress import Progress
from .repair import repair
from .transfer import copy_games


def write_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def chown_tree(path, uid, gid):
    for dirpath, dirnames, filenames in os.walk(path):
        for name in [dirpath] + [os.path.join(dirpath, n) for n in dirnames + filenames]:
            try:
                os.lchown(name, uid, gid)
            except OSError:
                pass


def helper_main(job_file: str, progress_file: str) -> int:
    prog = Progress(lambda st: write_json(progress_file, st))
    try:
        with open(job_file) as f:
            job = json.load(f)
        if hasattr(os, "geteuid") and os.geteuid() != 0:
            raise RuntimeError("The helper needs administrator rights.")
        d = find_disk(job["disk"])
        if d["problems"]:
            raise RuntimeError("Refusing to touch /dev/%s: %s" % (job["disk"], "; ".join(d["problems"])))
        if d["size"] != job["size"]:
            raise RuntimeError("/dev/%s changed since you picked it. Refresh and try again." % job["disk"])
        if job.get("e2fsck") not in E2FSCK_PATHS:
            raise RuntimeError("e2fsprogs not found. Install it with: brew install e2fsprogs")
        paths = {}

        def open_dev(path):
            if not re.fullmatch(r"/dev/r?disk\d+(s\d+)?", path):
                raise RuntimeError("Unexpected device path: %s" % path)
            fd = os.open(path, os.O_RDWR)
            paths[fd] = path
            return fd
        open_dev.close = lambda fd: (paths.pop(fd, None), os.close(fd))
        open_dev.path = lambda fd: paths[fd]  # as root the tools open the device themselves

        action, result = job["action"], None
        if action in ("games", "scan", "backup") and d["linux_part"]:
            # replay ROCKNIX's journal and fix small problems first; an unclean shutdown otherwise
            # leaves bitmaps that debugfs refuses to read
            prog.set(force=True, phase="check", fraction=0.0, message="Checking the card's storage partition")
            code = run_logged([job["e2fsck"], "-f", "-y", "/dev/" + d["linux_part"]], "check", prog)
            if code & ~3:
                raise RuntimeError("The card's storage partition has problems e2fsck couldn't fix (exit code %d). "
                                   "Try Repair, or back up and reflash." % code)
            if code:
                prog.log("Fixed some problems on the storage partition first (e.g. after an unclean shutdown)")
        if action == "games":
            result = copy_games(d, job["e2fsck"], job["games_dir"], prog, open_dev)
        elif action == "backup":
            result = backup_card(d, job["e2fsck"], job["dest_root"], prog, open_dev)
            if job.get("uid") is not None:  # hand the backup back to you
                chown_tree(job["dest_root"], job["uid"], job["gid"])
        elif action == "scan":
            result = scan_card(d, job["e2fsck"], prog, open_dev)
        elif action == "repair":
            repair(d, job["e2fsck"], prog, open_dev)
        else:
            raise RuntimeError("Unknown action %s" % action)
        for fd in list(paths):
            open_dev.close(fd)
        prog.set(force=True, done=True, ok=True, result=result)
        return 0
    except Exception as e:  # report everything to the app
        prog.log("ERROR: %s" % e)
        prog.set(force=True, done=True, ok=False, message=str(e))
        print(str(e), file=sys.stderr)
        return 1


def stage_games(games_dir: str) -> str:
    """Make an instant copy (APFS clone, no extra space) of the games folder where the admin helper
    is allowed to read it. Returns the staged folder; delete it when done."""
    os.makedirs(WORK_DIR, exist_ok=True)
    if os.stat(games_dir).st_dev != os.stat(WORK_DIR).st_dev:
        raise RuntimeError("Your games folder is on a different drive. Move it to this Mac's main drive "
                           "(anywhere in your home folder) and try again.")
    dest = os.path.join(WORK_DIR, "stage-%s" % secrets.token_hex(4))
    cmd = ["/bin/cp", "-cR", games_dir, dest] if sys.platform == "darwin" else \
        ["cp", "-R", "--reflink=auto", games_dir, dest]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        shutil.rmtree(dest, ignore_errors=True)
        raise RuntimeError("Couldn't prepare your games for copying: %s" % (r.stderr.strip() or "cp failed"))
    return dest
