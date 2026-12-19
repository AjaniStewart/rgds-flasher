"""Copying, listing and backing up games on a real ext4 image laid out like a booted ROCKNIX card."""
import os
import subprocess

import pytest

from conftest import FileDev, needs_e2fsprogs, tool
from rgds_flasher import ext4, transfer
from rgds_flasher.backup import backup_card, scan_card
from rgds_flasher.progress import Progress

pytestmark = needs_e2fsprogs

LAYOUT = ["mkdir /roms", "mkdir /roms/gba", "mkdir /games-internal", "mkdir /games-internal/roms",
          "mkdir /games-internal/roms/gba", "mkdir /games-internal/roms/nds", "mkdir /games-internal/roms/3ds",
          "mkdir /games-internal/roms/psx", "mkdir /games-external", "mkdir /.config"]
CARD = {"id": "disk6", "linux_part": "disk6s2", "fat_part": "disk6s1"}


@pytest.fixture
def e2fsck(monkeypatch):
    path = tool("e2fsck")
    monkeypatch.setattr(ext4, "E2FSCK_PATHS", [path])  # accept the test machine's e2fsck
    return path


@pytest.fixture
def games(tmp_path):
    root = tmp_path / "games"
    for rel, size in [("gba/Metroid Fusion (USA).gba", 700), ("nds/Mario Kart DS (USA).nds", 300_000),
                      ("3ds/Zelda.3ds", 50), ("PlayStation/Final Fantasy VII (USA)/FF7 (Disc 1).chd", 9000),
                      ("Pokémon Émeraude (France) & 'Friends'.gba", 33), ("n64/Mario.z64", 10)]:
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(os.urandom(size))
    return root


def listing(img, path):
    return ext4.dbg_ls(tool("debugfs"), img, path)


def test_finds_the_folder_rocknix_actually_uses(ext4_image):
    img = ext4_image(LAYOUT)
    prog = Progress()
    root, top = ext4.find_roms_root(tool("debugfs"), img, (), prog)
    assert root == "/games-internal/roms" and "nds" in top
    assert any("games-internal" in line for line in prog.state["log"])


def test_copies_only_new_games_into_existing_system_folders(ext4_image, games, e2fsck):
    img = ext4_image(LAYOUT)
    prog = Progress()
    n = transfer.copy_games(CARD, e2fsck, str(games), prog, FileDev(img))
    assert n == 5  # n64 has no folder on the card, so Mario.z64 is skipped
    assert "Metroid Fusion (USA).gba" in listing(img, "/games-internal/roms/gba")
    assert "Pokémon Émeraude (France) & 'Friends'.gba" in listing(img, "/games-internal/roms/gba")
    assert "FF7 (Disc 1).chd" in listing(img, "/games-internal/roms/psx/Final Fantasy VII (USA)")
    assert "Zelda.3ds" in listing(img, "/games-internal/roms/3ds")
    assert listing(img, "/games-internal/roms/n64") is None  # never creates new system folders
    assert "Metroid Fusion (USA).gba" not in listing(img, "/roms/gba")  # not the hidden folder
    assert transfer.copy_games(CARD, e2fsck, str(games), Progress(), FileDev(img)) == 0  # nothing new
    check = subprocess.run([e2fsck, "-fn", img], capture_output=True, text=True)
    assert check.returncode == 0, check.stdout


def test_refuses_a_card_that_rocknix_hasnt_set_up(ext4_image, games, e2fsck):
    img = ext4_image([])
    with pytest.raises(RuntimeError, match="no games folder"):
        transfer.copy_games(CARD, e2fsck, str(games), Progress(), FileDev(img))


def test_lists_and_backs_up_whats_on_the_card(ext4_image, games, e2fsck, tmp_path):
    img = ext4_image(LAYOUT)
    transfer.copy_games(CARD, e2fsck, str(games), Progress(), FileDev(img))
    summary = scan_card(CARD, e2fsck, Progress(), FileDev(img))
    systems = {s["name"]: s["files"] for s in summary["systems"]}
    assert systems == {"gba": 2, "nds": 1, "3ds": 1, "psx": 1}
    info = backup_card(CARD, e2fsck, str(tmp_path / "backups"), Progress(), FileDev(img))
    assert info["files"] == 5
    original = games / "nds" / "Mario Kart DS (USA).nds"
    copy = os.path.join(info["path"], "roms", "nds", "Mario Kart DS (USA).nds")
    assert open(copy, "rb").read() == original.read_bytes()
    assert os.path.exists(os.path.join(info["path"], "README.txt"))


def test_quotes_names_safely_for_debugfs():
    assert ext4.dq("a b (USA) & 'x'") == '"a b (USA) & \'x\'"'
    with pytest.raises(ValueError):
        ext4.dq('bad "quote"')
