"""Writing a ROCKNIX image (.img or .img.gz) to an open disk and reading it back to verify."""
from __future__ import annotations

import gzip
import os
import struct

from .config import CHUNK, SECTOR
from .progress import Progress, fmt

MAP_CELLS = 640  # cells in the UI's write map (64 x 10)
_ZERO = bytes(CHUNK)


def image_size(path) -> int:
    """Uncompressed size of an .img or .img.gz. gzip stores it modulo 4 GiB, so a stored size well
    below the compressed size means it wrapped around."""
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        if f.read(2) != b"\x1f\x8b" or size < 18:
            return max(size, 1)
        f.seek(-4, os.SEEK_END)
        isize = struct.unpack("<I", f.read(4))[0]
    while isize < size * 0.99:
        isize += 1 << 32
    return max(isize, 1)


class WriteMap:
    """Which parts of the image are written and verified, for the map on the UI's top screen.

    One character per cell: . waiting, w written, z written but empty (all zeros), v verified,
    y verified and empty, x didn't match the image."""

    def __init__(self, total: int, card_size: int = 0, cells: int = MAP_CELLS):
        self.total, self.card_size, self.n = max(total, 1), card_size, cells
        self.cells = bytearray(b"." * cells)
        self.data = bytearray(cells)  # 1 once a cell has held anything but zeros

    def _cells(self, start: int, length: int):
        a = min(start * self.n // self.total, self.n - 1)
        b = min(max((start + max(length, 1) - 1) * self.n // self.total, a), self.n - 1)
        return range(a, b + 1)

    def written(self, start: int, block: bytes):
        empty = memoryview(block) == memoryview(_ZERO)[:len(block)]
        for i in self._cells(start, len(block)):
            self.data[i] |= not empty
            self.cells[i] = ord("w" if self.data[i] else "z")

    def verified(self, start: int, length: int):
        for i in self._cells(start, length):
            self.cells[i] = ord("v" if self.data[i] else "y")

    def bad(self, start: int, length: int):
        for i in self._cells(start, length):
            self.cells[i] = ord("x")

    def view(self) -> dict:
        return {"cells": self.cells.decode(), "image": self.total, "card": self.card_size}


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


def write_image(image: str, fd: int, prog: Progress, verify: bool = True, card_size: int = 0):
    """Write image (.img or .img.gz) to the open disk fd, then read it back to verify.
    Reports a WriteMap as prog's map as it goes."""
    total = max(os.path.getsize(image), 1)
    wmap = WriteMap(image_size(image), card_size)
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
            wmap.written(written, block)
            written += len(block)
            prog.set(phase="write", fraction=min(raw.tell() / total, 1.0), map=wmap.view(),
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
                wmap.bad(checked, len(expected))
                prog.set(force=True, map=wmap.view())
                raise RuntimeError("Verification failed near %s: what's on the card doesn't match the "
                                   "image. The card may be worn out or fake-capacity." % fmt(checked))
            wmap.verified(checked, len(expected))
            checked += len(expected)
            prog.set(phase="verify", fraction=min(raw.tell() / total, 1.0), map=wmap.view(),
                     message="Verifying: %s checked" % fmt(checked))
    prog.log("Verified %s: the card matches the image" % fmt(checked))
