"""Command line: `rgds-flasher` starts the app; `--helper` is the root helper's entry point."""
from __future__ import annotations

import argparse
import sys


def main(argv=None):
    ap = argparse.ArgumentParser(prog="rgds-flasher",
                                 description="Flash, repair, back up and load games onto a ROCKNIX card "
                                             "for the Anbernic RG DS (macOS).")
    ap.add_argument("--port", type=int, default=0, help="port for the local web app (default: any free port)")
    ap.add_argument("--no-browser", action="store_true", help="don't open the browser automatically")
    ap.add_argument("--version", action="store_true", help="print the version and exit")
    ap.add_argument("--helper", help=argparse.SUPPRESS)  # run as root by privileged.run_root
    ap.add_argument("--progress", help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    if a.version:
        from . import __version__
        print(__version__)
        return
    if a.helper:
        from .helper import helper_main
        sys.exit(helper_main(a.helper, a.progress))
    from .server import serve
    serve(a.port, not a.no_browser)
