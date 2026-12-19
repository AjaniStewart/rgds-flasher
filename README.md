# RG DS Flasher

A small Mac app for the **Anbernic RG DS** running **[ROCKNIX](https://rocknix.org)** from a microSD card.
It flashes ROCKNIX, sets the card up so it actually boots on the RG DS, backs up and restores your games,
copies new games onto the card, and repairs a card that stopped booting. All from one window that looks like
the RG DS itself.

![RG DS Flasher](docs/images/screenshot.png)

## What it does

| Button | Action |
| --- | --- |
| **A · Erase & flash** | Downloads the right ROCKNIX image (or uses one you have), backs up the card's games first, writes and verifies the image, then points the boot config at the RG DS's device tree. |
| **B · Repair** | Checks and fixes both card partitions (`fsck_msdos` and `e2fsck`) without erasing anything. Try this first when the card stops booting. |
| **Y · Back up** | Copies the card's games (and the saves next to them) plus ROCKNIX's settings to `~/RG DS Backups/<date>`, and checks every file arrived. |
| **X · Copy new games** | Copies games from a folder you choose on your Mac into the card's ROCKNIX system folders. Only adds what's missing and never deletes anything. |
| **Fix boot config** | Re-points a card at the right device (RG DS, RG DS Plus, Powkiddy X55/X35s). No password needed. |

It also lists what's on the card, lets you pick an older ROCKNIX release if the newest one misbehaves,
and refuses to touch anything that looks like a Mac drive.

### The device

- **The lid** stays closed until a card is in the reader, then swings open. When a job ejects the card it shuts
  again and shows how the job went. Click it to open it anyway; click the hinge to close it.
- **Card sigils.** Every card gets its own glyph and name, like "Lime Pentagon", so you know which card is
  in the reader even though macOS calls it `disk6` one day and `disk4` the next. It's stored in a small
  `rgds-card.json` on the card's ROCKNIX partition (safe to delete) and survives reflashing.
- **The write map** on the top screen shows the image landing on the card, cell by cell, then the verify pass
  sweeping over it. A cell that doesn't match the image turns red.
- **Controllers** work: face buttons match the RG DS layout (A right, B bottom, X top, Y left), L/R pick the
  card, the d-pad moves around, Start presses, Select refreshes.

## Requirements

- macOS on Apple silicon or Intel
- [uv](https://docs.astral.sh/uv/) to run the app, and [e2fsprogs](https://e2fsprogs.sourceforge.net/) for the
  card's Linux partition. With [Homebrew](https://brew.sh):

  ```bash
  brew install uv e2fsprogs
  ```

  MacPorts works too (`sudo port install e2fsprogs`), and uv has
  [other installers](https://docs.astral.sh/uv/getting-started/installation/).
- A microSD card reader

The app opens a Terminal window for the steps that need `sudo` (iTerm is used instead if you have it; see
[How it works](#how-it-works)).

## Install

Install it as a command:

```bash
uv tool install git+https://github.com/AjaniStewart/rgds-flasher
```

Then run it from any folder:

```bash
rgds-flasher
```

Or, to run from a clone (needed for the [Raycast launcher](#optional-launch-from-raycast)):

```bash
git clone https://github.com/AjaniStewart/rgds-flasher.git
cd rgds-flasher
uv run rgds-flasher
```

Either way uv sets up a compatible Python for you. To update the installed command later, run
`uv tool upgrade rgds-flasher`. The app itself only uses the standard library.

## Run

The app opens in your browser at a private `http://127.0.0.1:…` address. Launching it again while it's
running just reopens the window. Stop it with **Quit**, or close the tab and it quits by itself after 15 minutes
(never while a job is running).

### Optional: launch from Raycast

If you use [Raycast](https://www.raycast.com) and run the app from a clone:

1. Open Raycast's settings → **Extensions** → **+** → **Add Script Directory**.
2. Pick the `raycast/` folder inside your clone.
3. Open Raycast, type **RG DS Flasher**, and press Return.

The launcher finds `uv` on its own and logs to `~/Library/Logs/rgds-flasher.log`.

## Using it

1. **Flash a new card:** choose the version and device, press **Download**, select the card, then **A**. Type
   the disk name (for example `disk6`) to confirm. Put the card in the RG DS and let the first boot finish;
   it grows the storage partition and reboots into the menu.
2. **Add games:** keep them in a folder on your Mac with one subfolder per system (for example
   `gba/`, `nds/`, `3ds/`), choose that folder under **Games**, insert the card, and press **X**. Folder names follow ROCKNIX's (`gba`, `nds`, `snes`, `psx`, …); friendly names
   like `Game Boy Advance` work too. Loose `.gba`, `.nds`, … files are sorted by extension.
3. **Card won't boot?** Press **B** first. If the boot config shows the wrong device, use the **Fix** button.

Shut the RG DS down from ROCKNIX's menu rather than pulling the card or letting the battery die. Unclean
shutdowns are what usually damage the storage partition.

## How it works

The card has a FAT partition (`ROCKNIX`: kernel, system and boot config) and an ext4 partition
(`STORAGE`: games, saves and settings). macOS can read and write the first but not the second, which is
where most of the design comes from:

- **Flashing** opens the whole disk through macOS's own `/usr/libexec/authopen`, which shows the system
  password dialog and hands back just that open disk.
- **Games, backups, repair and card listing** use `debugfs` and `e2fsck` from e2fsprogs, which need root.
  macOS only lets root open the card when it's started from a terminal app, so the app opens a small
  Terminal (or iTerm) window that asks for your password and runs the job with `sudo`.
- **Boot config** is a plain text edit on the FAT partition, so it needs no password.

Details are in [docs/architecture.md](docs/architecture.md), and what we learned about ROCKNIX on the RG DS
is in [docs/rocknix-on-rg-ds.md](docs/rocknix-on-rg-ds.md).

## Safety

- It only lists external, physical disks and refuses internal disks, your startup disk, and anything with
  APFS/HFS partitions. To erase a card you type its disk name, then hold the erase button until its ring
  fills.
- Before erasing a ROCKNIX card it offers a backup and stops if the backup fails.
- Every flash is read back and compared with the image.
- Game copies only add files, and each one is read back to confirm its size. The storage partition is
  checked with `e2fsck` before and after.
- The web UI is bound to `127.0.0.1` and every API call needs a per-launch token. Passwords are only ever
  typed into macOS's dialog or the terminal, never into the page.

## Troubleshooting

See [docs/troubleshooting.md](docs/troubleshooting.md): black screen on boot, games not showing up,
"Operation not permitted", ejecting, and Raycast.

## Development

```bash
uv sync
uv run pytest        # the ext4 tests need e2fsprogs
uv run ruff check .
```

See [docs/development.md](docs/development.md) for the project layout and how to test without a card.

## Disclaimer

Not affiliated with Anbernic or the ROCKNIX project. Use it with games you own. Erasing a card is
permanent; the tool asks you to confirm and offers a backup, but double-check the disk you pick.

## License

[MIT](LICENSE)
