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
