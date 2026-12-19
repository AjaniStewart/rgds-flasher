import io
import json

from rgds_flasher import releases

API = [
    {"tag_name": "20261215", "prerelease": True,
     "assets": [{"name": "ROCKNIX-RK3566.aarch64-20261215-Specific.img.gz", "size": 1, "browser_download_url": "x"}]},
    {"tag_name": "20261210", "draft": True, "assets": []},
    {"tag_name": "20261202", "published_at": "2026-12-02T10:00:00Z",
     "assets": [{"name": "ROCKNIX-RK3566.aarch64-20261201-Generic.img.gz", "size": 1, "browser_download_url": "x"},
                {"name": "ROCKNIX-RK3566.aarch64-20261201-Specific.img.gz", "size": 1412,
                 "browser_download_url": "https://example/x", "digest": "sha256:AB"}]},
    {"tag_name": "20261105", "assets": [{"name": "ROCKNIX-RK3588.aarch64-20261105.img.gz", "size": 1,
                                         "browser_download_url": "x"}]},
    {"tag_name": "20261001", "published_at": "2026-10-01T10:00:00Z",
     "assets": [{"name": "ROCKNIX-RK3566.aarch64-20261001-Specific.img.gz", "size": 99,
                 "browser_download_url": "x"}]},
]


class Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass


def test_lists_stable_releases_with_the_rg_ds_image(monkeypatch):
    monkeypatch.setattr(releases.urllib.request, "urlopen", lambda req, timeout=0: Resp(json.dumps(API).encode()))
    rels = releases.fetch_releases()
    assert [r["tag"] for r in rels] == ["20261202", "20261001"]
    assert rels[0]["name"].endswith("-Specific.img.gz") and rels[0]["sha256"] == "ab"
    assert rels[1]["sha256"] is None


def test_cached_image_needs_full_size_and_matching_checksum(tmp_path):
    rel = {"tag": "t", "name": "img.gz", "size": 4, "sha256": "abc"}
    assert releases.cached_image(rel, str(tmp_path)) is None
    (tmp_path / "img.gz").write_bytes(b"1234")
    assert releases.cached_image(rel, str(tmp_path)) is None  # no checksum record yet
    (tmp_path / "img.gz.sha256").write_text("abc")
    assert releases.cached_image(rel, str(tmp_path))["path"].endswith("img.gz")
