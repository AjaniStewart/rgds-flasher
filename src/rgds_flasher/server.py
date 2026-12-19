"""The local web server: serves the UI from web/ and a small JSON API, on 127.0.0.1 only.

Every API request must carry the per-launch token (X-Token) and a localhost Host header, so
other web pages and other users on the Mac can't drive it."""
from __future__ import annotations

import json
import os
import secrets
import sys
import threading
import time
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from urllib.parse import urlparse

from . import config
from .app import App
from .disks import list_disks
from .progress import Busy

STATIC = {"/": ("index.html", "text/html; charset=utf-8"),
          "/static/style.css": ("style.css", "text/css; charset=utf-8"),
          "/static/app.js": ("app.js", "text/javascript; charset=utf-8"),
          "/static/icon.svg": ("icon.svg", "image/svg+xml")}


def _asset(name: str) -> bytes:
    return resources.files("rgds_flasher").joinpath("web", name).read_bytes()


def _post_routes(app: App):
    """POST path -> handler(body). Each returns nothing; the response is the new app state."""
    return {
        "/api/release": lambda b: app.refresh_release(),
        "/api/release/select": lambda b: app.select_release(b.get("tag")),
        "/api/download": lambda b: app.start_download(),
        "/api/local": lambda b: app.use_local(b.get("path")),
        "/api/device": lambda b: app.settings.set_device(b.get("id")),
        "/api/flash": app.start_flash,
        "/api/repair": app.start_repair,
        "/api/backup": app.start_backup,
        "/api/scan": app.start_scan,
        "/api/fixboot": app.start_fixboot,
        "/api/games/copy": app.start_games,
        "/api/games/pick": lambda b: app.pick_games_dir(),
        "/api/games/dir": lambda b: app.settings.set_games_dir(b.get("path")),
        "/api/games/default": lambda b: app.reset_games_dir(),
        "/api/games/reveal": lambda b: app.reveal_games_dir(),
        "/api/games/use-backup": lambda b: app.use_backup_as_games(),
        "/api/backup/reveal": lambda b: app.reveal_backup(),
    }


class Handler(BaseHTTPRequestHandler):
    app = None  # type: App
    token = ""
    port = 0
    server_ref = None
    last_seen = 0.0
    routes = {}

    def log_message(self, *args):
        pass

    def _send(self, code, obj=None, body=None, ctype="application/json"):
        data = body if body is not None else json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def _allowed(self, api):
        if self.headers.get("Host") not in ("127.0.0.1:%d" % self.port, "localhost:%d" % self.port):
            self._send(403, {"error": "forbidden"})
            return False
        if api and not secrets.compare_digest(self.headers.get("X-Token", ""), self.token):
            self._send(403, {"error": "bad token"})
            return False
        return True

    def do_GET(self):
        Handler.last_seen = time.time()
        path = urlparse(self.path).path
        if not self._allowed(path.startswith("/api/")):
            return
        if path in STATIC:
            name, ctype = STATIC[path]
            return self._send(200, body=_asset(name), ctype=ctype)
        if path == "/api/state":
            return self._send(200, self.app.state())
        if path == "/api/games":
            return self._send(200, self.app.games())
        if path == "/api/disks":
            try:
                return self._send(200, {"disks": list_disks()})
            except Exception as e:
                return self._send(200, {"disks": [], "error": "Couldn't list disks: %s" % e})
        self._send(404, {"error": "not found"})

    def do_POST(self):
        Handler.last_seen = time.time()
        path = urlparse(self.path).path
        if not self._allowed(True):
            return
        try:
            n = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(min(n, 65536)) or b"{}") if n else {}
            if path == "/api/quit":
                if self.app.busy():
                    raise Busy("Wait for the current job to finish first")
                self._send(200, {"ok": True})
                threading.Thread(target=self.server_ref.shutdown, daemon=True).start()
                return
            route = self.routes.get(path)
            if not route:
                return self._send(404, {"error": "not found"})
            route(body)
            self._send(200, self.app.state())
        except Busy as e:
            self._send(409, {"error": str(e)})
        except (ValueError, RuntimeError) as e:
            self._send(400, {"error": str(e)})


def already_running():
    """URL of a flasher that's already running for this user, or None."""
    try:
        with open(config.RUN_FILE) as f:
            info = json.load(f)
        os.kill(int(info["pid"]), 0)
        with urllib.request.urlopen("http://127.0.0.1:%d/" % int(info["port"]), timeout=2) as r:
            if r.status == 200:
                return info["url"]
    except Exception:
        pass
    return None


def make_server(app: App, port: int = 0) -> ThreadingHTTPServer:
    Handler.app = app
    Handler.routes = _post_routes(app)
    Handler.token = secrets.token_urlsafe(24)
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    Handler.port = httpd.server_address[1]
    Handler.server_ref = httpd
    Handler.last_seen = time.time()
    return httpd


def _write_run_file(url):
    try:
        os.makedirs(os.path.dirname(config.RUN_FILE), exist_ok=True)
        fd = os.open(config.RUN_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump({"pid": os.getpid(), "port": Handler.port, "url": url}, f)
    except OSError:
        pass


def _remove_run_file():
    try:
        with open(config.RUN_FILE) as f:
            if json.load(f).get("pid") == os.getpid():
                os.remove(config.RUN_FILE)
    except (OSError, ValueError):
        pass


def serve(port=0, open_browser=True):
    existing = already_running()
    if existing:
        print("RG DS Flasher is already running: %s" % existing)
        if open_browser:
            webbrowser.open(existing)
        return
    app = App()
    app.start_background_refresh()
    httpd = make_server(app, port)
    url = "http://127.0.0.1:%d/#%s" % (Handler.port, Handler.token)
    _write_run_file(url)

    def idle_watch():  # the open tab polls every few seconds; once it's gone for a while, quit
        while True:
            time.sleep(30)
            if time.time() - Handler.last_seen > config.IDLE_QUIT and not app.busy():
                print("No browser tab for %d minutes, quitting." % (config.IDLE_QUIT // 60))
                httpd.shutdown()
                return
    threading.Thread(target=idle_watch, daemon=True).start()

    print("RG DS Flasher is running at %s" % url)
    print("Press Ctrl+C here (or the Quit button) to stop.")
    if sys.platform != "darwin":
        print("Note: flashing and repair only work on macOS.")
    if open_browser:
        webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
        _remove_run_file()
        print("Stopped.")
