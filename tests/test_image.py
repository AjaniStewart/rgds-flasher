import gzip
import os

import pytest

from rgds_flasher import image
from rgds_flasher.progress import Progress


@pytest.fixture
def data():
    return os.urandom(3 * 1024 * 1024 + 777)  # not a whole number of sectors


def write(tmp_path, data, compress):
    src = tmp_path / ("img.img.gz" if compress else "img.img")
    if compress:
        with gzip.open(src, "wb") as f:
            f.write(data)
    else:
        src.write_bytes(data)
    card = tmp_path / "card.bin"
    card.write_bytes(b"\xff" * (8 * 1024 * 1024))
    fd = os.open(card, os.O_RDWR)
    try:
        image.write_image(str(src), fd, Progress(), verify=True)
    finally:
        os.close(fd)
    return card.read_bytes()


@pytest.mark.parametrize("compress", [True, False])
def test_writes_and_verifies(tmp_path, data, compress):
    card = write(tmp_path, data, compress)
    assert card[:len(data)] == data
    pad = -len(data) % 512
    assert card[len(data):len(data) + pad] == b"\0" * pad  # padded to a whole sector


def test_verification_catches_a_bad_card(tmp_path, data, monkeypatch):
    real = image.read_full_fd

    def flaky(fd, n):
        b = real(fd, n)
        return b[:100] + bytes([b[100] ^ 1]) + b[101:] if len(b) > 200 else b
    monkeypatch.setattr(image, "read_full_fd", flaky)
    with pytest.raises(RuntimeError, match="Verification failed"):
        write(tmp_path, data, True)


def test_write_map_tracks_data_empty_and_verified(tmp_path):
    chunk = image.CHUNK
    data = os.urandom(chunk) + bytes(chunk) + os.urandom(chunk) + bytes(chunk)
    src = tmp_path / "img.img"
    src.write_bytes(data)
    card = tmp_path / "card.bin"
    card.write_bytes(b"\xff" * len(data))
    fd = os.open(card, os.O_RDWR)
    prog = Progress()
    try:
        image.write_image(str(src), fd, prog, verify=False, card_size=10**9)
        cells = prog.state["map"]["cells"]
        q = len(cells) // 4
        assert set(cells[:q]) == {"w"} and set(cells[q:2 * q]) == {"z"} and set(cells[2 * q:3 * q]) == {"w"}
        assert prog.state["map"]["image"] == len(data) and prog.state["map"]["card"] == 10**9
        image.write_image(str(src), fd, prog, verify=True)
        cells = prog.state["map"]["cells"]
        assert set(cells[:q]) == {"v"} and set(cells[q:2 * q]) == {"y"}
    finally:
        os.close(fd)


def test_write_map_marks_where_verify_failed(tmp_path, data, monkeypatch):
    real = image.read_full_fd
    calls = {"n": 0}

    def flaky_first_read(fd, n):
        b = real(fd, n)
        calls["n"] += 1
        return bytes([b[0] ^ 1]) + b[1:] if calls["n"] == 1 and len(b) > 10 else b
    monkeypatch.setattr(image, "read_full_fd", flaky_first_read)
    prog = Progress()
    src = tmp_path / "img.img"
    src.write_bytes(data)
    card = tmp_path / "card.bin"
    card.write_bytes(b"\xff" * (8 * 1024 * 1024))
    fd = os.open(card, os.O_RDWR)
    try:
        with pytest.raises(RuntimeError, match="Verification failed"):
            image.write_image(str(src), fd, prog, verify=True)
    finally:
        os.close(fd)
    assert prog.state["map"]["cells"][0] == "x"


@pytest.mark.parametrize("raw_size", [1000, 5 * 1024 * 1024])
def test_image_size_reads_the_gzip_trailer(tmp_path, raw_size):
    src = tmp_path / "img.img.gz"
    with gzip.open(src, "wb") as f:
        f.write(bytes(raw_size))
    assert image.image_size(str(src)) == raw_size
    plain = tmp_path / "img.img"
    plain.write_bytes(bytes(raw_size))
    assert image.image_size(str(plain)) == raw_size
