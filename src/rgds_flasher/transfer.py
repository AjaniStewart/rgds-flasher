"""Copying new games from the Mac into the card's ROCKNIX system folders."""
from __future__ import annotations

import os
import subprocess
import tempfile

from .ext4 import dbg_free, dbg_ls, debugfs_for, dq, find_roms_root, run_logged
from .library import scan_games
from .progress import Progress, fmt


def copy_games(d: dict, e2fsck: str, games_dir: str, prog: Progress, open_dev):
    if not d["linux_part"]:
        raise RuntimeError("This card has no STORAGE partition. Flash ROCKNIX first.")
    debugfs = debugfs_for(e2fsck)
    items, unknown = scan_games(games_dir)
    fd = open_dev("/dev/" + d["linux_part"])
    dev, fds = open_dev.path(fd), (fd,)
    prog.set(force=True, phase="scan", fraction=0.0, message="Reading the card's game folders")
    root, top = find_roms_root(debugfs, dev, fds, prog)
    if top is None:
        raise RuntimeError("There's no games folder on the card yet. Boot it in your RG DS once so ROCKNIX "
                           "can set up its storage, then try again.")
    card_dirs = {n.lower(): n for n, (is_dir, _) in top.items() if is_dir and n not in (".", "..")}
    listings = {}

    def listing(path, fresh=False):
        if fresh or path not in listings:
            listings[path] = dbg_ls(debugfs, dev, path, fds)
        return listings[path]

    plan, unmatched, bad_names, seen = [], {}, [], set()
    already = {}
    for it in items:
        sysdir = next((card_dirs[c] for c in it["candidates"] if c in card_dirs), None)
        if not sysdir:
            unmatched[it["group"]] = unmatched.get(it["group"], 0) + 1
            continue
        dest = root + "/" + sysdir + ("/" + it["subdir"] if it["subdir"] else "")
        try:
            dq(dest), dq(it["name"]), dq(it["src"])
        except ValueError:
            bad_names.append(it["name"])
            continue
        if (dest, it["name"]) in seen:
            continue
        seen.add((dest, it["name"]))
        lst = listing(dest)
        if lst is not None and it["name"] in lst:
            already[sysdir] = already.get(sysdir, 0) + 1
            continue
        plan.append(dict(it, dest=dest, sysdir=sysdir))

    for g, n in sorted(unmatched.items()):
        prog.log("Skipped %d file(s) in '%s': no matching folder on the card" % (n, g))
    for n in bad_names[:5]:
        prog.log("Skipped '%s': its name has a quote or line break" % n)
    if unknown:
        prog.log("Skipped %d loose file(s) of an unrecognised type, e.g. %s" % (len(unknown), unknown[0]))
    for s, n in sorted(already.items()):
        prog.log("%s: %d already on the card" % (s, n))
    if not plan:
        prog.log("Nothing new to copy.")
        return 0

    need = sum(it["size"] + 4096 for it in plan)
    free = dbg_free(debugfs, dev, fds)
    if need > free - 64 * 10**6:
        raise RuntimeError("Not enough space: the new games need %s but the card has %s free."
                           % (fmt(need), fmt(free)))
    prog.log("Copying %d file(s), %s (card has %s free)" % (len(plan), fmt(need), fmt(free)))

    made, done_bytes, total = set(), 0, max(sum(it["size"] for it in plan), 1)
    batches, cur, cur_bytes = [], [], 0
    for it in plan:
        if cur and (len(cur) >= 40 or cur_bytes + it["size"] > 512 * 10**6):
            batches.append(cur)
            cur, cur_bytes = [], 0
        cur.append(it)
        cur_bytes += it["size"]
    batches.append(cur)

    for batch in batches:
        cmds, cwd = [], None
        for it in batch:
            # create missing nested folders inside the system folder (never new system folders)
            path = root + "/" + it["sysdir"]
            for comp in (it["subdir"].split("/") if it["subdir"] else []):
                child = path + "/" + comp
                parent = listing(path)
                if child not in made and not (parent and comp in parent and parent[comp][0]):
                    cmds.append("mkdir " + dq(child))
                    made.add(child)
                path = child
            if cwd != it["dest"]:
                cmds.append("cd " + dq(it["dest"]))
                cwd = it["dest"]
            cmds.append("write %s %s" % (dq(it["src"]), dq(it["name"])))
        fd, cmdfile = tempfile.mkstemp(suffix=".debugfs")
        with os.fdopen(fd, "w", errors="surrogateescape") as f:
            f.write("\n".join(cmds) + "\n")
        try:
            r = subprocess.run([debugfs, "-w", "-f", cmdfile, dev], capture_output=True, text=True,
                               errors="surrogateescape", pass_fds=fds)
        finally:
            os.remove(cmdfile)
        for dest in {it["dest"] for it in batch}:  # read back what landed on the card
            lst = listing(dest, fresh=True) or {}
            for it in (x for x in batch if x["dest"] == dest):
                got = lst.get(it["name"])
                if not got or got[1] != it["size"]:
                    errs = [ln for ln in r.stderr.splitlines() if ln.strip() and not ln.startswith("debugfs ")]
                    raise RuntimeError("Copying '%s' failed%s" % (it["name"], (": " + errs[-1]) if errs else ""))
        for it in batch:
            done_bytes += it["size"]
        prog.set(force=True, phase="copy", fraction=done_bytes / total,
                 message="Copying games: %s of %s" % (fmt(done_bytes), fmt(total)))
        prog.log("Copied %d file(s): %s" % (len(batch), ", ".join(it["name"] for it in batch[:3])
                                           + (" …" if len(batch) > 3 else "")))

    counts = {}
    for it in plan:
        counts[it["sysdir"]] = counts.get(it["sysdir"], 0) + 1
    prog.log("Added: " + ", ".join("%s %d" % kv for kv in sorted(counts.items())))
    prog.set(force=True, phase="check", fraction=1.0, message="Double-checking the STORAGE partition")
    code = run_logged([e2fsck, "-f", "-y", dev], "check", prog, fds)
    if code & ~3:
        raise RuntimeError("The final check found problems it couldn't fix (e2fsck exit code %d)." % code)
    return len(plan)
