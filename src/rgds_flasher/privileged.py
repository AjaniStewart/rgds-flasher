"""Running a job in the root helper through sudo in a terminal window.

debugfs, e2fsck and fsck_msdos must open the card's partitions themselves, which needs root.
macOS only allows that for root processes started from a terminal app: `sudo` in iTerm works,
while processes started through the system password dialog get "Operation not permitted". So
the app writes a small script, opens it in iTerm (or Terminal), you type your password for sudo
there, and the helper (`python -m rgds_flasher --helper ...`) reports back through JSON files.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import shlex
import subprocess
import sys
import time

from .config import WORK_DIR
from .helper import write_json
from .progress import Cancelled

ITERM = "/Applications/iTerm.app"
PASSWORD_TIMEOUT = 300  # seconds to wait for the password before giving up


def build_run_script(helper_cmd: str, exit_file: str) -> str:
    """The shell script the terminal runs: sudo the helper, record its exit code, close."""
    return ("#!/bin/bash\ncd /\nclear\n"
            "echo 'RG DS Flasher needs administrator rights to read and write the card.'; echo\n"
            "sudo -p 'Mac password for %%u: ' %s\ncode=$?\necho $code > %s\n"
            "if [ $code = 0 ]; then echo; echo 'Done. This window closes by itself.'; sleep 2\n"
            "else echo; echo 'Something went wrong; the details are in RG DS Flasher.'; sleep 6; fi\nexit\n"
            % (helper_cmd, shlex.quote(exit_file)))


def terminal_applescript(run_file: str, use_iterm: bool) -> str:
    """AppleScript that opens a new terminal window running run_file."""
    cmd = ("/bin/bash " + shlex.quote(run_file)).replace("\\", "\\\\").replace('"', '\\"')
    if use_iterm:
        return 'tell application "iTerm"\nactivate\ncreate window with default profile command "%s"\nend tell' % cmd
    return 'tell application "Terminal"\nactivate\ndo script "%s"\nend tell' % cmd


def run_root(action: str, params: dict, prog):
    """Run an action in the root helper and relay its progress into prog. Returns its result."""
    os.makedirs(WORK_DIR, exist_ok=True)
    jid = secrets.token_hex(4)
    job_file = os.path.join(WORK_DIR, "job-%s.json" % jid)
    progress_file = os.path.join(WORK_DIR, "progress-%s.json" % jid)
    exit_file = os.path.join(WORK_DIR, "exit-%s" % jid)
    run_file = os.path.join(WORK_DIR, "run-%s.sh" % jid)
    write_json(job_file, dict(params, action=action))
    helper_cmd = " ".join(shlex.quote(x) for x in [sys.executable, "-m", "rgds_flasher", "--helper", job_file,
                                                     "--progress", progress_file])
    with open(run_file, "w") as f:
        f.write(build_run_script(helper_cmd, exit_file))
    os.chmod(run_file, 0o700)
    use_iterm = os.path.isdir(ITERM)
    term = "iTerm" if use_iterm else "Terminal"
    seen = [0]

    def relay():
        try:
            with open(progress_file) as f:
                st = json.load(f)
        except (OSError, ValueError):
            return {}
        for line in st.get("log", [])[seen[0]:]:
            prog.log(line)
        seen[0] = len(st.get("log", []))
        if not st.get("done"):
            prog.set(force=True, phase=st.get("phase", "starting"), fraction=st.get("fraction", 0.0),
                     message=st.get("message", ""))
        return st

    try:
        r = subprocess.run(["osascript", "-e", terminal_applescript(run_file, use_iterm)],
                           capture_output=True, text=True)
        if r.returncode != 0:
            err = (r.stderr or "").strip()
            if "-1743" in err or "not allowed" in err.lower():
                raise RuntimeError("macOS didn't let RG DS Flasher open %s. Allow it under System Settings > "
                                   "Privacy & Security > Automation, then try again." % term)
            raise RuntimeError("Couldn't open %s: %s" % (term, re.sub(r"^.*execution error: ", "", err)))
        prog.set(force=True, message="Type your Mac password in the %s window that just opened" % term)
        started, st = time.time(), {}
        while not os.path.exists(exit_file):
            time.sleep(0.5)
            st = relay() or st
            if not st and time.time() - started > PASSWORD_TIMEOUT:
                raise RuntimeError("Timed out waiting for the password in %s. Try again." % term)
        time.sleep(0.3)
        st = relay() or st
        try:
            with open(exit_file) as f:
                code = int(f.read().strip() or 1)
        except (OSError, ValueError):
            code = 1
    finally:
        for path in (job_file, progress_file, exit_file, run_file):
            try:
                os.remove(path)
            except OSError:
                pass
    if st.get("done"):
        if st.get("ok"):
            return st.get("result")
        raise RuntimeError(st.get("message") or "The helper failed")
    if code != 0:
        raise Cancelled()  # sudo was cancelled or the password was wrong; nothing ran
    raise RuntimeError("The helper exited without reporting back")
