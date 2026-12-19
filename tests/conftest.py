"""Test setup: a throwaway HOME (so settings, caches and backups never touch yours) and helpers."""
import os
import shutil
import subprocess
import tempfile

_HOME = tempfile.mkdtemp(prefix="rgds-test-home-")
os.environ["HOME"] = _HOME  # must happen before rgds_flasher is imported (its paths derive from HOME)

import pytest  # noqa: E402


def tool(name):
    """An e2fsprogs tool: Homebrew's or MacPorts' install on a Mac, the system one on Linux."""
    for d in ("/opt/homebrew/opt/e2fsprogs/sbin", "/usr/local/opt/e2fsprogs/sbin", "/opt/local/sbin",
              "/usr/sbin", "/sbin"):
        if os.path.exists(os.path.join(d, name)):
            return os.path.join(d, name)
    return shutil.which(name)


HAVE_E2FSPROGS = all(tool(t) for t in ("mke2fs", "debugfs", "e2fsck"))
needs_e2fsprogs = pytest.mark.skipif(not HAVE_E2FSPROGS, reason="needs e2fsprogs: brew install e2fsprogs")


@pytest.fixture
def home():
    return _HOME


@pytest.fixture
def ext4_image(tmp_path):
    """Make an ext4 image laid out like a booted ROCKNIX card; returns its path."""
    def make(commands, size=300 * 1024 * 1024):
        img = tmp_path / "storage.ext4"
        with open(img, "wb") as f:  # sparse file; macOS has no `truncate` command
            f.truncate(size)
        subprocess.run([tool("mke2fs"), "-q", "-t", "ext4", "-L", "STORAGE", str(img)], check=True)
        cmdfile = tmp_path / "setup.debugfs"
        cmdfile.write_text("\n".join(commands) + "\n")
        subprocess.run([tool("debugfs"), "-w", "-f", str(cmdfile), str(img)], check=True, capture_output=True)
        return str(img)
    return make


class FileDev:
    """Stands in for the app's open_dev(): opens an image file instead of a real disk."""

    def __init__(self, image):
        self.image, self.fds = image, {}

    def __call__(self, path):
        fd = os.open(self.image, os.O_RDWR)
        self.fds[fd] = self.image
        return fd

    def close(self, fd):
        self.fds.pop(fd, None)
        os.close(fd)

    def path(self, fd):
        return self.fds[fd]
