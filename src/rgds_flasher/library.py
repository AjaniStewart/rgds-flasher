"""Your games folder on the Mac: which files go into which system folder."""
from __future__ import annotations

import os

from .config import EXT_MAP, FOLDER_ALIASES, JUNK


def skip_name(name: str) -> bool:
    return name.startswith(".") or name in JUNK


def scan_games(root: str):
    """Return (items, unrecognised) for a games folder on this Mac."""
    root = os.path.abspath(os.path.expanduser(root))
    items, unknown = [], []
    for entry in sorted(os.listdir(root)):
        if skip_name(entry):
            continue
        full = os.path.join(root, entry)
        if os.path.isdir(full):
            key = entry.lower()
            cands = [key] + [c for c in FOLDER_ALIASES.get(key, []) if c != key]
            for dirpath, dirnames, filenames in os.walk(full):
                dirnames[:] = sorted(x for x in dirnames if not skip_name(x))
                sub = os.path.relpath(dirpath, full)
                sub = "" if sub == "." else sub
                for fn in sorted(filenames):
                    p = os.path.join(dirpath, fn)
                    if skip_name(fn) or not os.path.isfile(p):
                        continue
                    items.append({"src": p, "name": fn, "subdir": sub, "size": os.path.getsize(p),
                                  "candidates": cands, "group": entry, "how": "folder"})
        elif os.path.isfile(full):
            cands = EXT_MAP.get(os.path.splitext(entry)[1].lower().lstrip("."))
            if cands:
                items.append({"src": full, "name": entry, "subdir": "", "size": os.path.getsize(full),
                              "candidates": cands, "group": cands[0], "how": "extension"})
            else:
                unknown.append(entry)
    return items, unknown


def summarize_games(root: str) -> dict:
    items, unknown = scan_games(root)
    groups = {}
    for it in items:
        g = groups.setdefault(it["group"], {"name": it["group"], "files": 0, "bytes": 0, "how": it["how"]})
        g["files"] += 1
        g["bytes"] += it["size"]
    return {"dir": root, "groups": sorted(groups.values(), key=lambda g: g["name"].lower()),
            "files": len(items), "bytes": sum(i["size"] for i in items),
            "unknown": len(unknown), "unknown_examples": unknown[:5]}
