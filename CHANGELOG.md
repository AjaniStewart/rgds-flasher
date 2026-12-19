# Changelog

## 0.3.0 (2026-12-19)

- No default games folder: you choose one the first time. (The old default, `~/Downloads/roms`, and its
  button are gone; a folder you already chose is kept.)
- e2fsprogs from MacPorts (`/opt/local/sbin`) is found as well as Homebrew's.
- Install with `uv tool install git+https://github.com/AjaniStewart/rgds-flasher`, no clone needed.
- Docs: generic install steps, `brew --prefix` paths that work on Intel and Apple silicon, Terminal first.
- CI runs the tests and lint on macOS with Python 3.9, 3.12 and 3.13.

## 0.2.0 (2026-12-19)

- Restructured into a uv-managed Python package (`src/` layout, `rgds-flasher` command) with tests and docs.
- The web UI's HTML, CSS and JavaScript now live in separate files under `src/rgds_flasher/web/`.
- Games, backups, repair and card listing run as root via `sudo` in an iTerm/Terminal window, since macOS
  refuses raw partition access to processes started from the administrator dialog.
- Games are copied into `/storage/games-internal/roms`, the folder ROCKNIX actually reads, and the storage
  partition is checked with `e2fsck` before any game is read or written.
- The Raycast launcher moved to `raycast/` and runs the app with `uv`.

## 0.1.0 (2026-12-19)

- First version as a single script: flash with verify, set the RG DS device tree, repair, back up, copy
  games, Raycast launcher and icon.
