"""Finding and downloading ROCKNIX releases that have the RG DS image (GitHub)."""
from __future__ import annotations

import hashlib
import json
import os
import urllib.request

from .config import ASSET_RE, REPO
from .progress import fmt


def fetch_releases(limit: int = 6) -> list:
    """The newest stable ROCKNIX releases that have the RK3566 'Specific' image, newest first."""
    req = urllib.request.Request("https://api.github.com/repos/%s/releases?per_page=20" % REPO,
                                 headers={"Accept": "application/vnd.github+json", "User-Agent": "rgds-flasher"})
    with urllib.request.urlopen(req, timeout=20) as r:
        data = json.load(r)
    out = []
    for rel in data:
        if rel.get("draft") or rel.get("prerelease"):
            continue
        for a in rel.get("assets", []):
            if ASSET_RE.match(a.get("name", "")):
                digest = a.get("digest") or ""
                out.append({"tag": rel.get("tag_name"), "published": (rel.get("published_at") or "")[:10],
                            "name": a["name"], "size": int(a["size"]), "url": a["browser_download_url"],
                            "sha256": digest[7:].lower() if digest.startswith("sha256:") else None,
                            "page": rel.get("html_url")})
                break
        if len(out) >= limit:
            break
    if not out:
        raise RuntimeError("No recent ROCKNIX release has an RK3566 'Specific' image.")
    return out


def cached_image(rel: dict, cache_dir: str):
    """The downloaded image for rel if it's complete (and its checksum matched), else None."""
    path = os.path.join(cache_dir, rel["name"])
    if not os.path.isfile(path) or os.path.getsize(path) != rel["size"]:
        return None
    if rel["sha256"]:
        try:
            with open(path + ".sha256") as f:
                if f.read().strip() != rel["sha256"]:
                    return None
        except OSError:
            return None
    return {"path": path, "name": rel["name"], "size": rel["size"], "source": "download",
            "label": "ROCKNIX %s (downloaded%s)" % (rel["tag"], ", checksum OK" if rel["sha256"] else "")}


def download_image(rel: dict, cache_dir: str, on_progress) -> str:
    """Download rel's image into cache_dir, checking size and GitHub's sha256. Returns the digest."""
    os.makedirs(cache_dir, exist_ok=True)
    dest = os.path.join(cache_dir, rel["name"])
    part = dest + ".part"
    h, got = hashlib.sha256(), 0
    req = urllib.request.Request(rel["url"], headers={"User-Agent": "rgds-flasher"})
    with urllib.request.urlopen(req, timeout=60) as r, open(part, "wb") as f:
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            f.write(b)
            h.update(b)
            got += len(b)
            on_progress(got, rel["size"])
    if got != rel["size"]:
        raise RuntimeError("Download incomplete (%s of %s). Try again." % (fmt(got), fmt(rel["size"])))
    digest = h.hexdigest()
    if rel["sha256"] and digest != rel["sha256"]:
        os.remove(part)
        raise RuntimeError("Checksum mismatch: the download is corrupt. Try again.")
    os.replace(part, dest)
    with open(dest + ".sha256", "w") as f:
        f.write(digest)
    return digest
