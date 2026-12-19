import pytest

from rgds_flasher import disks

CARD = {"DeviceIdentifier": "disk6", "Size": 62_500_000_000, "Partitions": [
    {"DeviceIdentifier": "disk6s1", "Size": 2_100_000_000, "Content": "Microsoft Basic Data", "VolumeName": "ROCKNIX"},
    {"DeviceIdentifier": "disk6s2", "Size": 60_400_000_000, "Content": "Linux Filesystem"}]}
MAC_DRIVE = {"DeviceIdentifier": "disk4", "Size": 4_000_000_000_000, "Partitions": [
    {"DeviceIdentifier": "disk4s1", "Size": 209_715_200, "Content": "EFI", "VolumeName": "EFI"},
    {"DeviceIdentifier": "disk4s2", "Size": 3_999_000_000_000, "Content": "Apple_APFS"}]}


@pytest.fixture
def fake_diskutil(monkeypatch):
    info = {"disk6": {"TotalSize": 62_500_000_000, "MediaName": "SD Card Reader", "Internal": False},
            "disk4": {"TotalSize": 4_000_000_000_000, "MediaName": "Samsung T7", "Internal": False},
            "/": {"ParentWholeDisk": "disk3"}}

    def plist(cmd):
        if cmd[1:3] == ["list", "-plist"]:
            return {"AllDisksAndPartitions": [CARD, MAC_DRIVE]}
        return info.get(cmd[-1], {})
    monkeypatch.setattr(disks, "_plist", plist)
    return info


def test_rocknix_card_is_usable(fake_diskutil):
    d = disks.find_disk("disk6")
    assert d["problems"] == [] and d["rocknix"]
    assert d["fat_part"] == "disk6s1" and d["linux_part"] == "disk6s2"


def test_mac_drive_is_refused(fake_diskutil):
    d = disks.find_disk("disk4")
    assert any("Mac (APFS/HFS)" in p for p in d["problems"])
    assert d["warnings"]  # bigger than 512 GB


def test_internal_and_startup_disks_are_refused(fake_diskutil):
    fake_diskutil["disk6"]["Internal"] = True
    assert "Internal disk" in disks.describe_disk(CARD, boot=None)["problems"]
    assert any("startup disk" in p for p in disks.describe_disk(CARD, boot="disk6")["problems"])


def test_missing_disk_has_a_clear_error(fake_diskutil):
    with pytest.raises(RuntimeError, match="isn't connected"):
        disks.find_disk("disk9")


def test_authopen_rejects_anything_but_disk_devices():
    with pytest.raises(RuntimeError):
        disks.authopen("/etc/passwd")


def test_a_card_with_a_sigil_file_is_recognised(fake_diskutil, tmp_path):
    from rgds_flasher import sigil
    cid = sigil.write_card_id(str(tmp_path), sigil.new_id())
    fake_diskutil["disk6s1"] = {"MountPoint": str(tmp_path)}
    d = disks.find_disk("disk6")
    assert d["card_id"] == cid and d["sigil"]["name"] == sigil.describe(cid)["name"]
    del fake_diskutil["disk6s1"]
    assert disks.find_disk("disk6")["sigil"] is None  # not mounted: unknown, not a new card
