import os
import threading

from rgds_flasher.settings import Settings


def make(tmp_path):
    return Settings(threading.Lock(), str(tmp_path / "config.json"))


def test_no_games_folder_until_you_choose_one(tmp_path):
    (tmp_path / "Downloads" / "roms").mkdir(parents=True)  # a likely-looking folder isn't picked for you
    s = make(tmp_path)
    assert s.games_dir() is None
    assert s.device()["id"] == "rg-ds"


def test_choices_persist(tmp_path):
    s = make(tmp_path)
    other = tmp_path / "games"
    other.mkdir()
    s.set_games_dir(str(other))
    s.set_device("rg-ds-plus")
    again = Settings(threading.Lock(), s.path)
    assert again.games_dir() == str(other) and again.device()["id"] == "rg-ds-plus"


def test_backup_becomes_games_folder_only_when_none_is_set(tmp_path):
    s = make(tmp_path)
    bk = tmp_path / "backup"
    (bk / "roms").mkdir(parents=True)
    assert s.record_backup({"path": str(bk), "files": 3, "bytes": 30}) is True
    assert s.games_dir() == os.path.join(str(bk), "roms")
    assert s.last_backup()["files"] == 3
    assert s.record_backup({"path": str(bk), "files": 4, "bytes": 40}) is False
