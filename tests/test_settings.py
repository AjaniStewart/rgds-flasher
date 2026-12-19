import os
import threading

from rgds_flasher import settings as settings_mod
from rgds_flasher.settings import Settings


def make(tmp_path, monkeypatch, default_exists=True):
    default = tmp_path / "Downloads" / "roms"
    if default_exists:
        default.mkdir(parents=True)
    monkeypatch.setattr(settings_mod, "DEFAULT_GAMES_DIR", str(default))
    return Settings(threading.Lock(), str(tmp_path / "config.json")), str(default)


def test_defaults_to_downloads_roms(tmp_path, monkeypatch):
    s, default = make(tmp_path, monkeypatch)
    assert s.games_dir() == default
    assert s.device()["id"] == "rg-ds"


def test_choices_persist(tmp_path, monkeypatch):
    s, _ = make(tmp_path, monkeypatch)
    other = tmp_path / "games"
    other.mkdir()
    s.set_games_dir(str(other))
    s.set_device("rg-ds-plus")
    again = Settings(threading.Lock(), s.path)
    assert again.games_dir() == str(other) and again.device()["id"] == "rg-ds-plus"


def test_backup_becomes_games_folder_only_when_none_is_set(tmp_path, monkeypatch):
    s, _ = make(tmp_path, monkeypatch, default_exists=False)
    s.data.pop("games_dir", None)
    bk = tmp_path / "backup"
    (bk / "roms").mkdir(parents=True)
    assert s.record_backup({"path": str(bk), "files": 3, "bytes": 30}) is True
    assert s.games_dir() == os.path.join(str(bk), "roms")
    assert s.last_backup()["files"] == 3
    assert s.record_backup({"path": str(bk), "files": 4, "bytes": 40}) is False
