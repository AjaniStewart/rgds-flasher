# Architecture

RG DS Flasher is a local web app: a small Python HTTP server (standard library only) on `127.0.0.1`, a
static UI in `web/`, and a root helper for the steps that need `sudo`.

## Layout

```
src/rgds_flasher/
├── cli.py          command line: `rgds-flasher`, and `--helper` (the root helper's entry point)
├── server.py       HTTP server: static files, JSON API, token/Host checks, single instance, idle quit
├── app.py          App: release/image state, games folder, what the UI shows (state())
├── actions.py      the card actions behind A/B/X/Y, listing and Fix boot config
├── jobs.py         one background job at a time; unmount → work → eject; authopen device access
├── privileged.py   runs a job as root via sudo in a Terminal/iTerm window and relays its progress
├── helper.py       the root helper (runs as root): validates the disk, runs the job, reports via JSON
├── settings.py     saved choices: games folder, device, latest backup
├── config.py       constants, paths, device and folder tables
├── progress.py     Progress reporting, size formatting, exceptions
├── disks.py        diskutil: list/describe/unmount/eject disks; authopen
├── image.py        write an .img/.img.gz to an open disk and verify it
├── bootconfig.py   read/write the FDT line in extlinux/extlinux.conf
├── sigil.py        the card's id (rgds-card.json on the ROCKNIX partition) and the glyph/name derived from it
├── boot_setup.py   mount the ROCKNIX partition and set the device tree
├── ext4.py         debugfs/e2fsck helpers: listing, free space, finding the games folder
├── library.py      your games folder: which file goes into which system folder
├── transfer.py     copy new games onto the card
├── backup.py       list the card's games; back them up to the Mac
├── repair.py       fsck_msdos + e2fsck
├── releases.py     ROCKNIX releases on GitHub; download and cache the image
└── web/            index.html, style.css, app.js, icon.svg
```

## Privilege model

| Step | Needs | How |
| --- | --- | --- |
| List disks, mount/eject, edit boot config | nothing | `diskutil`, plain file edits |
| Write the image | raw write to `/dev/rdiskN` | `/usr/libexec/authopen` (system password dialog) passes an open file descriptor back to the app |
| Games, backup, repair, card listing | root for `debugfs`/`e2fsck`/`fsck_msdos` | `sudo` in a Terminal/iTerm window running `python -m rgds_flasher --helper` |

Why not one mechanism for everything? On macOS:

- Processes started through the system password dialog (`osascript … with administrator privileges`) get
  *Operation not permitted* when opening a removable disk's partitions, and can't read `~/Downloads`.
- `debugfs` can't reuse the descriptor `authopen` returns: opening `/dev/fd/N` re-checks the device's
  permissions (*Permission denied*).
- `sudo` from a terminal app can open the partitions (that's how `sudo dd` and `sudo e2fsck` work).

### The root helper

`privileged.run_root()` writes a job file to `~/Library/Caches/RGDSFlasher/work/` (not privacy-protected,
so root can read it) and a short shell script, then asks Terminal (or iTerm, if installed) via AppleScript
to run that script. The script runs `sudo <venv python> -m rgds_flasher --helper job.json --progress progress.json` and writes the
exit code to a file. The app polls the progress file, relays it to the UI, and finishes when the exit file
appears. If `sudo` fails or is cancelled, nothing ran and the card is left unchanged.

The helper re-validates the disk (same size, no Mac partitions, external) before touching it. Games to copy
are first cloned (APFS clone, no extra space) into the same work folder, and backups are handed back to your
user with `chown`.

## The card

```
disk6   (62.5 GB)
├─ disk6s1  FAT32  "ROCKNIX"  KERNEL, SYSTEM, device_trees/, extlinux/extlinux.conf,  (/flash on the device)
│                             rgds-card.json (the app's card id)
└─ disk6s2  ext4   "STORAGE"  games-internal/roms/<system>/, .config/, …             (/storage on the device)
```

ROCKNIX shows `/storage/games-internal/roms` at `/storage/roms` through a mount, so the app writes into
`games-internal/roms` and only into system folders that already exist there.

## Card identity

macOS numbers disks in the order they appear, and every card flashed from the same image has the same
partition UUIDs, so neither identifies a card. The app keeps a random 16-hex-digit id in `rgds-card.json` on
the ROCKNIX partition (a plain FAT write, no password). `disks.describe_disk` reads it when that partition
is mounted, and `sigil.describe` turns it into the glyph (shape, hue, inner mark, notches, turn) and the
two-word name the UI shows. A flash reads the id before erasing and `boot_setup.set_boot_device` writes it
back afterwards.

## Progress the UI draws

A job's state (`JobRunner.job_view`) has `phase`, `fraction`, `message` and `log`, plus `sigil` (the card
it's working on) and, for a flash, `map`: `image.WriteMap` as one character per cell (`.` waiting,
`w` written, `z` written but all zeros, `v`/`y` verified, `x` didn't match), with the image and card sizes.
The top screen draws it on a canvas.

## HTTP API

All `/api/*` calls need the `X-Token` header (the token is in the URL fragment the app opens) and a
`127.0.0.1`/`localhost` Host header. `GET /api/state`, `/api/disks` and `/api/games` read. The `POST`
routes are listed in `server._post_routes()`, and each returns the new state.
