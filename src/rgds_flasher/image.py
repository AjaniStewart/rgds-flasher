"""Writing a ROCKNIX image (.img or .img.gz) to an open disk and reading it back to verify."""
from __future__ import annotations

import gzip
import os

from .config import CHUNK, SECTOR
from .progress import Progress, fmt


def open_image(path):
    raw = open(path, "rb")
    magic = raw.read(2)
    raw.seek(0)
    if magic == b"\x1f\x8b":
        return raw, gzip.GzipFile(fileobj=raw, mode="rb")
    return raw, raw


def read_full(f, n: int) -> bytes:
    chunks, got = [], 0
    while got < n:
        b = f.read(n - got)
        if not b:
            break
        chunks.append(b)
        got += len(b)
    return b"".join(chunks)


def read_full_fd(fd: int, n: int) -> bytes:
    chunks, got = [], 0
    while got < n:
        b = os.read(fd, n - got)
        if not b:
            break
        chunks.append(b)
        got += len(b)
    return b"".join(chunks)


def write_all(fd: int, data: bytes):
    view = memoryview(data)
    while view:
        view = view[os.write(fd, view):]


def write_image(image: str, fd: int, prog: Progress, verify: bool = True):
    """Write image (.img or .img.gz) to the open disk fd, then read it back to verify."""
    total = max(os.path.getsize(image), 1)
    written = 0
    os.lseek(fd, 0, os.SEEK_SET)
    raw, src = open_image(image)
    with raw:
        while True:
            block = read_full(src, CHUNK)
            if not block:
                break
            if len(block) % SECTOR:  # raw disks take whole sectors only
                block += b"\0" * (SECTOR - len(block) % SECTOR)
            try:
                write_all(fd, block)
            except OSError as e:
                raise RuntimeError("Writing failed after %s (%s). Is the card big enough and not "
                                   "write-protected?" % (fmt(written), e.strerror)) from e
            written += len(block)
            prog.set(phase="write", fraction=min(raw.tell() / total, 1.0),
                     message="Writing to the card: %s written" % fmt(written))
    try:
        os.fsync(fd)
    except OSError:
        pass
    prog.log("Wrote %s to the card" % fmt(written))
    if not verify:
        return
    checked = 0
    os.lseek(fd, 0, os.SEEK_SET)
    raw, src = open_image(image)
    with raw:
        while True:
            expected = read_full(src, CHUNK)
            if not expected:
                break
            got = read_full_fd(fd, len(expected) + (-len(expected) % SECTOR))
            if got[:len(expected)] != expected:
                raise RuntimeError("Verification failed near %s: what's on the card doesn't match the "
                                   "image. The card may be worn out or fake-capacity." % fmt(checked))
            checked += len(expected)
            prog.set(phase="verify", fraction=min(raw.tell() / total, 1.0),
                     message="Verifying: %s checked" % fmt(checked))
    prog.log("Verified %s: the card matches the image" % fmt(checked))
