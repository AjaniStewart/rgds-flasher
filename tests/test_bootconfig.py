import pytest

from rgds_flasher.bootconfig import device_by_dtb, read_boot_dtb, write_boot_dtb

RG_DS = "rk3568-anbernic-rg-ds.dtb"


def volume(tmp_path, conf, dtbs=(RG_DS,)):
    (tmp_path / "extlinux").mkdir()
    (tmp_path / "device_trees").mkdir()
    (tmp_path / "extlinux" / "extlinux.conf").write_text(conf)
    for name in dtbs:
        (tmp_path / "device_trees" / name).write_text("dtb")
    return str(tmp_path)


@pytest.mark.parametrize("conf, old", [
    ("LABEL ROCKNIX\n  LINUX /KERNEL\n  FDT /device_trees/rk3566-powkiddy-x55.dtb\n  APPEND x\n",
     "rk3566-powkiddy-x55.dtb"),
    ("LABEL ROCKNIX\n\tLINUX /KERNEL\n\tFDT\t/device_trees/rk3566-powkiddy-x55.dtb\n", "rk3566-powkiddy-x55.dtb"),
    ("LABEL ROCKNIX\n  LINUX /KERNEL\n  FDTDIR /device_trees\n  APPEND x\n", "(auto)"),
    ("LABEL ROCKNIX\n  LINUX /KERNEL\n  APPEND x\n", None),
    ("LABEL ROCKNIX\n  LINUX /KERNEL\n  FDT /device_trees/%s\n" % RG_DS, RG_DS),
])
def test_points_extlinux_at_the_rg_ds(tmp_path, conf, old):
    mount = volume(tmp_path, conf)
    assert write_boot_dtb(mount, RG_DS) == old
    assert read_boot_dtb(mount) == RG_DS
    text = (tmp_path / "extlinux" / "extlinux.conf").read_text()
    assert text.count("FDT") == 1 and "APPEND" in text or "LINUX" in text


def test_refuses_a_device_the_image_doesnt_support(tmp_path):
    mount = volume(tmp_path, "LABEL ROCKNIX\n  LINUX /KERNEL\n  FDT /device_trees/x.dtb\n", dtbs=())
    with pytest.raises(RuntimeError, match="doesn't support"):
        write_boot_dtb(mount, RG_DS)


def test_refuses_something_that_isnt_a_boot_config(tmp_path):
    with pytest.raises(RuntimeError, match="boot config"):
        write_boot_dtb(volume(tmp_path, "garbage\n"), RG_DS)


def test_device_lookup():
    assert device_by_dtb(RG_DS)["name"] == "Anbernic RG DS"
    assert device_by_dtb("nope.dtb") is None
