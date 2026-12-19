# Changelog

## 0.4.0 (2026-12-19)

- **The lid.** The window is closed while no card is in the reader. Plug a card in and the lid swings open and
  the top screen powers on; when a job ejects the card the lid shuts again, and its back shows how the job went.
  Click the lid (or press A or Start on a controller) to open it without a card; click the hinge to close it.
  **Quit** closes the lid for good, with a stopped message on its back.
- **Card sigils.** Each card gets a glyph and a two-word name ("Lime Pentagon") that stay with it, unlike
  `disk6`, which macOS renumbers every time you plug the card in. The id lives in `rgds-card.json` on the
  card's ROCKNIX partition. Flashing and Fix boot config write it (a reflashed card keeps its sigil), and
  **Give this card a sigil** adds one to an existing card without a password.
- **Write map.** While flashing, the top screen shows the image as a grid of cells that fill as they're
  written (empty regions stay dark) and turn blue as they're verified. If the card doesn't match the image,
  the cell where it failed turns red.
- **Controllers.** Any controller the browser sees drives the app. Face buttons follow the RG DS layout by
  position (A right, B bottom, X top, Y left), L/R pick the card, the d-pad moves focus, Start presses the
  focused control, Select refreshes. Supported controllers rumble when a job ends.
- **Hold to erase.** After typing the disk's name, hold the erase button (or Return, or A) until its ring fills.
  Letting go stops it.
- Respects the system's Reduce Motion setting.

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
