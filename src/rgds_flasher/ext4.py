"""Reading and writing the card's ext4 STORAGE partition with e2fsprogs (debugfs, e2fsck)."""
from __future__ import annotations

import os
import re
import subprocess
import tempfile

from .config import E2FSCK_PATHS, ROMS_ROOTS
from .progress import fmt


def run_logged(cmd, tag, prog, fds=()):
    r = subprocess.run(cmd, capture_output=True, text=True, pass_fds=fds)
    for line in (r.stdout + r.stderr).splitlines():
        if line.strip():
            prog.log("[%s] %s" % (tag, line.rstrip()))
    return r.returncode


def dq(s: str) -> str:
    """Quote an argument for a debugfs command line."""
    if '"' in s or "\n" in s or "\r" in s:
        raise ValueError("name contains a quote or line break")
    return '"%s"' % s


def dbg_ls(debugfs: str, dev: str, path: str, fds=()):
    """{name: (is_dir, size)} for a directory on the card, or None if it doesn't exist."""
    r = subprocess.run([debugfs, "-R", "ls -p " + dq(path), dev], capture_output=True, text=True,
                       errors="surrogateescape", pass_fds=fds)
    out = {}
    for line in r.stdout.splitlines():
        if not (line.startswith("/") and line.endswith("/")):
            continue
        parts = line[1:-1].split("/")  # inode/mode/uid/gid/name/size ("" for folders)
        if len(parts) < 6:
            continue
        out["/".join(parts[4:-1])] = (parts[1].startswith("04"), int(parts[-1]) if parts[-1].isdigit() else 0)
    return out if "." in out else None


def dbg_free(debugfs: str, dev: str, fds=()) -> int:
    r = subprocess.run([debugfs, "-R", "stats -h", dev], capture_output=True, text=True, pass_fds=fds)
    vals = dict(re.findall(r"^(Free blocks|Block size):\s+(\d+)", r.stdout, re.M))
    if len(vals) < 2:
        raise RuntimeError("Couldn't read free space on the card's STORAGE partition.")
    return int(vals["Free blocks"]) * int(vals["Block size"])


def debugfs_for(e2fsck: str) -> str:
    if e2fsck not in E2FSCK_PATHS:
        raise RuntimeError("e2fsprogs not found. Install it with: brew install e2fsprogs")
    debugfs = os.path.join(os.path.dirname(e2fsck), "debugfs")
    if not os.access(debugfs, os.X_OK):
        raise RuntimeError("debugfs not found next to e2fsck. Reinstall with: brew reinstall e2fsprogs")
    return debugfs


def card_tree(debugfs: str, dev: str, fds, root: str):
    """Walk a folder on the card, one debugfs run per folder depth.
    Returns a list of (path, size) for every file, or None if the folder doesn't exist."""
    files, level, first, skipped = [], [root], True, 0
    while level:
        fd, cmdfile = tempfile.mkstemp(suffix=".debugfs")
        with os.fdopen(fd, "w", errors="surrogateescape") as f:
            f.write("".join("ls -p %s\n" % dq(p) for p in level))
        try:
            r = subprocess.run([debugfs, "-f", cmdfile, dev], capture_output=True, text=True,
                               errors="surrogateescape", pass_fds=fds)
        finally:
            os.remove(cmdfile)
        sections, cur = [], None
        for line in r.stdout.splitlines():
            if line.startswith("debugfs: "):
                cur = {}
                sections.append(cur)
            elif cur is not None and line.startswith("/") and line.endswith("/"):
                parts = line[1:-1].split("/")
                if len(parts) >= 6:
                    cur["/".join(parts[4:-1])] = (parts[1].startswith("04"),
                                                  int(parts[-1]) if parts[-1].isdigit() else 0)
        if first and (not sections or "." not in sections[0]):
            return None
        first = False
        nxt = []
        for path, entries in zip(level, sections):
            for name, (is_dir, size) in entries.items():
                if name in (".", ".."):
                    continue
                full = path.rstrip("/") + "/" + name
                if '"' in full or "\n" in full:
                    skipped += 1
                elif is_dir:
                    nxt.append(full)
                else:
                    files.append((full, size))
        level = nxt
    return files


def find_roms_root(debugfs: str, dev: str, fds, prog=None):
    """Return (root, listing) for the folder ROCKNIX reads games from, or (None, None)."""
    if prog:
        top = dbg_ls(debugfs, dev, "/", fds)
        if top is None:  # debugfs couldn't read the partition at all: say why
            r = subprocess.run([debugfs, "-R", "stats -h", dev], capture_output=True, text=True, pass_fds=fds)
            errs = [ln for ln in (r.stderr or "").splitlines() if ln.strip()]
            prog.log("Couldn't read the STORAGE partition: %s" % (" / ".join(errs[-3:]) or "no output from debugfs"))
        else:
            names = sorted(n for n, (is_dir, _) in top.items() if is_dir and n not in (".", "..", "lost+found"))
            prog.log("Card storage folders: %s" % (", ".join(names) or "(none: ROCKNIX hasn't set this card up yet)"))
        r = subprocess.run([debugfs, "-R", "stats -h", dev], capture_output=True, text=True, pass_fds=fds)
        fields = r"Filesystem volume name|Filesystem state|Block count|Block size|Filesystem features"
        st = dict(re.findall(r"^(%s):\s*(.*)$" % fields, r.stdout, re.M))
        if st:
            size = int(st.get("Block count", "0") or 0) * int(st.get("Block size", "0") or 0)
            prog.log("STORAGE partition: label %s, %s, state %s" % (st.get("Filesystem volume name", "?"), fmt(size),
                                                                     st.get("Filesystem state", "?")))
            if size and size < 1 * 10**9:
                prog.log("It's still the small partition from the image, so ROCKNIX hasn't finished its first "
                         "boot on this card (it grows the partition to fill the card then).")
    found = {}
    for root in ROMS_ROOTS:
        lst = dbg_ls(debugfs, dev, root, fds)
        if lst is not None:
            found[root] = lst
    root = next((r for r in ROMS_ROOTS if r in found), None)
    if root and prog:
        prog.log("Games folder ROCKNIX uses: /storage%s" % root)
        hidden = [r for r in found if r != root and r == "/roms"]
        for h in hidden:
            files = card_tree(debugfs, dev, fds, h) or []
            if files:
                prog.log("Note: %d file(s), %s, sit in the card's plain /roms folder, which ROCKNIX hides. "
                         "They were probably copied by an older version of this app; they're harmless and "
                         "were left alone." % (len(files), fmt(sum(sz for _, sz in files))))
    return root, (found[root] if root else None)


def summarize_card(files, root="/roms") -> dict:
    systems = {}
    loose = 0
    for path, size in files:
        rel = path[len(root) + 1:]
        if "/" not in rel:
            loose += 1
            continue
        s = systems.setdefault(rel.split("/")[0], {"name": rel.split("/")[0], "files": 0, "bytes": 0})
        s["files"] += 1
        s["bytes"] += size
    return {"systems": sorted(systems.values(), key=lambda x: -x["bytes"]), "loose": loose,
            "files": len(files), "bytes": sum(sz for _, sz in files)}


def dump_errors(stderr: str):
    return [ln for ln in stderr.splitlines() if ln.strip() and not ln.startswith("debugfs ")
            and "changing ownership" not in ln and "while setting" not in ln]
