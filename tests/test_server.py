"""The local web server: static files, the token and Host checks, and a few API calls."""
import json
import threading
import urllib.error
import urllib.request

import pytest

from rgds_flasher import app as app_mod
from rgds_flasher import server


@pytest.fixture
def running(monkeypatch, tmp_path):
    monkeypatch.setattr(app_mod, "fetch_releases", lambda: (_ for _ in ()).throw(RuntimeError("offline")))
    a = app_mod.App(cache_dir=str(tmp_path / "cache"))
    httpd = server.make_server(a, 0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield a, "http://127.0.0.1:%d" % server.Handler.port, server.Handler.token
    httpd.shutdown()
    httpd.server_close()


def call(base, path, token=None, body=None, host=None):
    req = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(),
                                 method="GET" if body is None else "POST")
    if token:
        req.add_header("X-Token", token)
    if host:
        req.add_header("Host", host)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def test_serves_the_ui_and_its_assets(running):
    _, base, _ = running
    status, html = call(base, "/")
    assert status == 200 and b"/static/app.js" in html
    for path in ("/static/app.js", "/static/style.css", "/static/icon.svg"):
        assert call(base, path)[0] == 200


def test_api_needs_the_token_and_a_local_host(running):
    _, base, token = running
    assert call(base, "/api/state")[0] == 403
    assert call(base, "/api/state", token="wrong")[0] == 403
    assert call(base, "/api/state", token=token, host="evil.example")[0] == 403
    status, body = call(base, "/api/state", token=token)
    assert status == 200 and json.loads(body)["device"]["id"] == "rg-ds"


def test_setting_the_games_folder(running, tmp_path):
    a, base, token = running
    (tmp_path / "mygames" / "gba").mkdir(parents=True)
    (tmp_path / "mygames" / "gba" / "x.gba").write_bytes(b"1")
    assert call(base, "/api/games/dir", token, {"path": str(tmp_path / "mygames")})[0] == 200
    games = json.loads(call(base, "/api/games", token)[1])
    assert games["files"] == 1 and games["groups"][0]["name"] == "gba"
    assert call(base, "/api/games/dir", token, {"path": "/nope"})[0] == 400


def test_flash_requires_typing_the_disk_name(running, monkeypatch):
    a, base, token = running
    monkeypatch.setattr(a, "checked_disk", lambda body: {"id": "disk6", "rocknix": True})
    status, body = call(base, "/api/flash", token, {"disk": "disk6", "size": 1, "confirm": "disk4"})
    assert status == 400 and b"Type disk6 to confirm" in body
