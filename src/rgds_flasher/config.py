"""Constants, paths and device tables shared by the whole app."""
from __future__ import annotations

import os
import re
import sys

# --------------------------------------------------------------------------- ROCKNIX releases

REPO = "ROCKNIX/distribution"
# The RK3566 "Specific" image is the one whose release table lists the Anbernic RG DS.
ASSET_RE = re.compile(r"^ROCKNIX-RK3566\.aarch64-.+-Specific\.img\.gz$")

# The Specific image is shared by these devices and boots the X55's device tree until
# extlinux/extlinux.conf is pointed at the right one, so the app sets it after every flash.
DEVICES = [
    {"id": "rg-ds", "name": "Anbernic RG DS", "dtb": "rk3568-anbernic-rg-ds.dtb"},
    {"id": "rg-ds-plus", "name": "Anbernic RG DS Plus", "dtb": "rk3568-anbernic-rg-ds-plus.dtb"},
    {"id": "x55", "name": "Powkiddy X55", "dtb": "rk3566-powkiddy-x55.dtb"},
    {"id": "x35s", "name": "Powkiddy X35s", "dtb": "rk3566-powkiddy-x35s.dtb"},
]
DEFAULT_DEVICE = "rg-ds"

# --------------------------------------------------------------------------- disks

CHUNK = 4 * 1024 * 1024  # write/verify block size
SECTOR = 512  # raw disks only take whole sectors
BIG_DISK = 512 * 10**9  # warn above this: most SD cards are smaller
MAC_CONTENT = {"Apple_APFS", "Apple_HFS", "Apple_HFSX", "Apple_APFS_ISC",
               "Apple_APFS_Recovery", "Apple_Boot", "Apple_CoreStorage"}
LINUX_CONTENT = {"Linux Filesystem", "Linux", "0FC63DAF-8483-4772-8E79-3D69D8477DE4"}

# Where ROCKNIX keeps games on the STORAGE partition. /storage/roms is a mount over
# /storage/games-internal/roms, so a plain /roms on the partition is hidden while ROCKNIX runs.
ROMS_ROOTS = ["/games-internal/roms", "/internal-storage/roms", "/roms"]

# --------------------------------------------------------------------------- tools


def _tool(path: str) -> str:
    """The macOS tool at path, or just its name (found on PATH) elsewhere, e.g. in tests."""
    return path if os.path.exists(path) else os.path.basename(path)


DISKUTIL = _tool("/usr/sbin/diskutil")
FSCK_MSDOS = _tool("/sbin/fsck_msdos")
AUTHOPEN = _tool("/usr/libexec/authopen")
# Fixed install locations only, never a PATH lookup: the root helper refuses any e2fsck that isn't
# listed here, so a tampered job file can't get it to run some other program as root.
E2FSCK_PATHS = ["/opt/homebrew/opt/e2fsprogs/sbin/e2fsck",  # Homebrew, Apple silicon
                "/usr/local/opt/e2fsprogs/sbin/e2fsck",  # Homebrew, Intel
                "/opt/homebrew/sbin/e2fsck", "/usr/local/sbin/e2fsck",  # Homebrew, if linked
                "/opt/local/sbin/e2fsck"]  # MacPorts (`sudo port install e2fsprogs`)


def find_e2fsck():
    """e2fsck from Homebrew (`brew install e2fsprogs`) or MacPorts, or None."""
    return next((p for p in E2FSCK_PATHS if os.access(p, os.X_OK)), None)


# --------------------------------------------------------------------------- your files

if sys.platform == "darwin":
    CACHE_DIR = os.path.expanduser("~/Library/Caches/RGDSFlasher")  # not privacy-protected
    CONFIG_PATH = os.path.expanduser("~/Library/Application Support/RGDSFlasher/config.json")
else:
    CACHE_DIR = os.path.expanduser("~/.cache/rgds-flasher")
    CONFIG_PATH = os.path.expanduser("~/.config/rgds-flasher/config.json")

WORK_DIR = os.path.join(CACHE_DIR, "work")  # job files for the root helper
RUN_FILE = os.path.join(os.path.dirname(CONFIG_PATH), "running.json")  # single-instance marker
BACKUP_ROOT = os.path.expanduser("~/RG DS Backups")
IDLE_QUIT = 15 * 60  # quit after this long with no browser tab open (and nothing running)

# --------------------------------------------------------------------------- games folders

# Loose files are sorted by extension into the first of these folders that exists on the card.
# (Ambiguous types such as .zip, .iso, .chd, .bin need to sit in a system subfolder instead.)
EXT_MAP = {
    "nds": ["nds"], "gba": ["gba"], "gbc": ["gbc"], "gb": ["gb"], "nes": ["nes"], "fds": ["fds"],
    "sfc": ["snes"], "smc": ["snes"], "n64": ["n64"], "z64": ["n64"], "v64": ["n64"],
    "md": ["genesis", "megadrive"], "gen": ["genesis", "megadrive"], "smd": ["genesis", "megadrive"],
    "sms": ["mastersystem"], "gg": ["gamegear"], "32x": ["sega32x"], "pce": ["pcengine", "tg16"],
    "ngp": ["ngp"], "ngc": ["ngpc"], "ws": ["wonderswan"], "wsc": ["wonderswancolor"], "vb": ["virtualboy"],
    "lnx": ["atarilynx"], "a26": ["atari2600"], "a78": ["atari7800"], "col": ["colecovision"],
    "cso": ["psp"], "sg": ["sg-1000"], "3ds": ["3ds"],
}
# Friendly folder names on your Mac that map onto ROCKNIX's folder names.
FOLDER_ALIASES = {
    "nintendo ds": ["nds"], "ds": ["nds"], "game boy advance": ["gba"], "gameboy advance": ["gba"],
    "game boy": ["gb"], "gameboy": ["gb"], "game boy color": ["gbc"], "gameboy color": ["gbc"],
    "super nintendo": ["snes"], "snes": ["snes"], "sfc": ["snes"], "super famicom": ["snes"],
    "famicom": ["nes"], "fc": ["nes"], "nintendo 64": ["n64"], "nintendo 3ds": ["3ds"],
    "playstation": ["psx"], "ps1": ["psx"], "psone": ["psx"], "playstation portable": ["psp"],
    "genesis": ["genesis", "megadrive"], "mega drive": ["megadrive", "genesis"],
    "megadrive": ["megadrive", "genesis"], "md": ["megadrive", "genesis"],
    "master system": ["mastersystem"], "game gear": ["gamegear"], "dreamcast": ["dreamcast"],
    "pc engine": ["pcengine", "tg16"], "turbografx-16": ["tg16", "pcengine"],
    "neo geo pocket color": ["ngpc"], "arcade": ["arcade", "mame"], "mame": ["mame", "arcade"],
}
JUNK = {"Thumbs.db", "desktop.ini", "Icon\r"}
