# Development

## Setup

```bash
brew install uv e2fsprogs
uv sync                 # creates .venv with the app (editable) and dev tools
uv run rgds-flasher     # run from source
```

## Checks

```bash
uv run pytest           # unit + integration tests
uv run ruff check .     # lint (pyflakes, pycodestyle, isort, bugbear, pyupgrade)
uv run ruff check --fix .
```

The tests run on macOS and Linux and never touch real disks, your settings or your backups (`conftest.py`
points `HOME` at a temporary folder before the package is imported):

| Test file | Covers |
| --- | --- |
| `test_disks.py` | diskutil parsing and the safety checks (Mac drives, internal and startup disks) |
| `test_bootconfig.py` | editing `extlinux.conf` for different layouts |
| `test_sigil.py` | the card id file, the glyph/name it maps to, storing it when setting the boot device |
| `test_image.py` | writing `.img`/`.img.gz`, sector padding, catching a bad card on verify, the write map |
| `test_library.py` | mapping your games folder onto system folders |
| `test_ext4.py` | copying, listing and backing up games on a real ext4 image (needs e2fsprogs) |
| `test_releases.py` | picking the right GitHub release asset, the download cache |
| `test_settings.py` | saved choices: games folder, device, latest backup |
| `test_privileged.py` | the sudo script and AppleScript the root helper uses |
| `test_server.py` | static files, token/Host checks, API calls |

## Testing without a card

`test_ext4.py` shows the pattern: build an ext4 image with `mke2fs`, create ROCKNIX's folders with
`debugfs`, and pass an `open_dev` stand-in (`conftest.FileDev`) that opens the image instead of a disk.
`transfer.copy_games`, `backup.backup_card` and `backup.scan_card` all accept it.

For the whole app, put fake `diskutil`, `osascript` and `sudo` scripts first on `PATH`. The modules call
these tools by name when the macOS paths don't exist. Alternatively, run `server.make_server` from a small
script that replaces `disks.list_disks`, `jobs.unmount`, `jobs.eject` and `actions.run_root` with stand-ins
(and `App.start_flash` with one that writes to a temp file). Replace all of them: a stand-in disk list alone
still lets jobs call the real `diskutil`.

To try the controller support without a controller, the UI's `padLoop()` reads `navigator.getGamepads()`,
which you can replace from the browser console. It runs on `requestAnimationFrame`, so the tab has to be
visible.

## Conventions

- Standard library only at runtime; Python 3.9+ (the version Apple's Command Line Tools ship).
- Small modules with one job each (see [architecture.md](architecture.md)). The web UI lives in `web/` as
  separate HTML, CSS and JavaScript files.
- User-facing messages say what happened and what to do next. Nothing touches a disk without re-checking
  it's the one the user picked.

## Releasing

Bump `version` in `pyproject.toml` and `src/rgds_flasher/__init__.py`, add a `CHANGELOG.md` entry, and tag
the commit (`git tag v0.2.0`).
