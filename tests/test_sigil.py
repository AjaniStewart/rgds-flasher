"""Card sigils: the id file on the ROCKNIX partition and the glyph/name derived from it."""
import json

import pytest

from rgds_flasher import sigil


def test_descriptor_is_stable_and_well_formed():
    a, b = sigil.describe("0123456789abcdef"), sigil.describe("0123456789abcdef")
    assert a == b
    color, shape = a["name"].split(" ")
    assert color in dict(sigil.COLORS) and shape in sigil.SHAPES
    assert a["shape"] == shape.lower() and a["hue"] == dict(sigil.COLORS)[color]
    assert a["mark"] in sigil.MARKS and 0 <= a["notches"] <= 3 and a["turn"] % 30 == 0


def test_ids_spread_over_many_names():
    names = {sigil.describe(sigil.new_id())["name"] for _ in range(400)}
    assert len(names) > 40  # 80 possible


def test_write_then_read(tmp_path):
    cid = sigil.new_id()
    assert sigil.write_card_id(str(tmp_path), cid) == cid
    assert sigil.read_card_id(str(tmp_path)) == cid
    assert json.loads((tmp_path / sigil.SIGIL_FILE).read_text())["id"] == cid


@pytest.mark.parametrize("content", ["", "not json", "[]", '{"id": "../../etc"}', '{"id": 5}'])
def test_bad_or_missing_files_read_as_no_sigil(tmp_path, content):
    assert sigil.read_card_id(str(tmp_path)) is None
    (tmp_path / sigil.SIGIL_FILE).write_text(content)
    assert sigil.read_card_id(str(tmp_path)) is None


def test_refuses_to_write_a_bad_id(tmp_path):
    with pytest.raises(ValueError):
        sigil.write_card_id(str(tmp_path), "nope")


@pytest.fixture
def boot_mount(tmp_path):
    """A mounted ROCKNIX partition, as macOS shows it."""
    (tmp_path / "extlinux").mkdir()
    conf = "LABEL ROCKNIX\n  LINUX /KERNEL\n  FDT /device_trees/x55.dtb\n"
    (tmp_path / "extlinux" / "extlinux.conf").write_text(conf)
    (tmp_path / "device_trees").mkdir()
    (tmp_path / "device_trees" / "rk3568-anbernic-rg-ds.dtb").write_bytes(b"dtb")
    return tmp_path


def test_setting_the_boot_device_stores_the_sigil(boot_mount, monkeypatch):
    from rgds_flasher import boot_setup
    from rgds_flasher.config import DEVICES
    from rgds_flasher.progress import Progress
    monkeypatch.setattr(boot_setup, "find_disk", lambda did: {"fat_part": "disk6s1", "parts": []})
    monkeypatch.setattr(boot_setup, "part_mountpoint", lambda part: str(boot_mount))
    prog, cid = Progress(), sigil.new_id()
    boot_setup.set_boot_device("disk6", DEVICES[0], prog, card_id=cid)
    assert sigil.read_card_id(str(boot_mount)) == cid
    assert prog.state["sigil"] == sigil.describe(cid)


def test_assigning_a_sigil_to_an_existing_card(boot_mount, monkeypatch, tmp_path):
    from rgds_flasher import actions
    from rgds_flasher import app as app_mod
    card = {"id": "disk6", "size": 64, "problems": [], "fat_part": "disk6s1", "card_id": None}
    monkeypatch.setattr(actions, "find_disk", lambda did: card)
    monkeypatch.setattr(actions, "part_mountpoint", lambda part: str(boot_mount))
    a = app_mod.App(cache_dir=str(tmp_path / "cache"))
    a.assign_sigil({"disk": "disk6", "size": 64})
    cid = sigil.read_card_id(str(boot_mount))
    assert sigil.valid_id(cid)
    card["card_id"] = cid
    a.assign_sigil({"disk": "disk6", "size": 64})  # a card that has one keeps it
    assert sigil.read_card_id(str(boot_mount)) == cid
